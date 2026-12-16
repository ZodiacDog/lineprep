//! AI backends: manual copy/paste, and any OpenAI-compatible Chat Completions endpoint.

use anyhow::{anyhow, bail, Result};
use serde_json::{json, Value};
use std::time::Duration;

#[derive(Debug, Clone)]
pub struct OpenAiConfig {
    /// e.g. https://api.openai.com/v1, https://api.x.ai/v1, http://localhost:11434/v1
    pub base_url: String,
    pub model: String,
    pub api_key: Option<String>,
    pub timeout: Duration,
}

impl OpenAiConfig {
    /// Read RECIPE_AI_BASE_URL, RECIPE_AI_MODEL and (optional) RECIPE_AI_API_KEY.
    pub fn from_env() -> Result<Self> {
        let base_url = std::env::var("RECIPE_AI_BASE_URL").map_err(|_| {
            anyhow!("set RECIPE_AI_BASE_URL (e.g. https://api.openai.com/v1, https://api.x.ai/v1, http://localhost:11434/v1)")
        })?;
        let model = std::env::var("RECIPE_AI_MODEL").map_err(|_| anyhow!("set RECIPE_AI_MODEL (the model name your endpoint serves)"))?;
        let api_key = std::env::var("RECIPE_AI_API_KEY").ok().filter(|k| !k.is_empty());
        let secs = std::env::var("RECIPE_AI_TIMEOUT_SECS")
            .ok()
            .and_then(|s| s.parse().ok())
            .unwrap_or(120);
        Ok(Self {
            base_url,
            model,
            api_key,
            timeout: Duration::from_secs(secs),
        })
    }
}

#[derive(Debug, Clone)]
pub enum Backend {
    /// Write prompts to files; the user pastes them into any AI and pastes answers back.
    Manual,
    OpenAi(OpenAiConfig),
}

impl Backend {
    pub fn name(&self) -> &'static str {
        match self {
            Backend::Manual => "manual",
            Backend::OpenAi(_) => "openai-compatible",
        }
    }
    pub fn model(&self) -> Option<String> {
        match self {
            Backend::Manual => None,
            Backend::OpenAi(c) => Some(c.model.clone()),
        }
    }
}

/// One chat completion. Returns the assistant's text.
pub fn chat(cfg: &OpenAiConfig, system: &str, user: &str) -> Result<String> {
    let url = format!("{}/chat/completions", cfg.base_url.trim_end_matches('/'));
    let body = json!({
        "model": cfg.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.2,
    });
    let agent = ureq::AgentBuilder::new().timeout(cfg.timeout).build();
    let mut req = agent.post(&url).set("Content-Type", "application/json");
    if let Some(k) = &cfg.api_key {
        req = req.set("Authorization", &format!("Bearer {k}"));
    }
    let resp = match req.send_string(&body.to_string()) {
        Ok(r) => r,
        Err(ureq::Error::Status(code, r)) => {
            let text = r.into_string().unwrap_or_default();
            let excerpt: String = text.chars().take(300).collect();
            bail!("AI endpoint returned HTTP {code}: {excerpt}");
        }
        Err(e) => bail!("could not reach AI endpoint {url}: {e}"),
    };
    let v: Value = serde_json::from_str(&resp.into_string()?).map_err(|e| anyhow!("AI endpoint did not return JSON: {e}"))?;
    v["choices"][0]["message"]["content"]
        .as_str()
        .map(str::to_string)
        .ok_or_else(|| anyhow!("AI response has no choices[0].message.content"))
}

/// A tiny local HTTP server for tests: answers every request with a canned body and
/// hands back what it received. Not used by the CLI.
#[doc(hidden)]
pub mod mock {
    use std::io::{BufRead, BufReader, Read, Write};
    use std::net::TcpListener;
    use std::sync::mpsc;
    use std::thread;

    /// What the mock server saw.
    #[derive(Debug, Clone)]
    pub struct Seen {
        pub request_line: String,
        pub headers: Vec<(String, String)>,
        pub body: String,
    }

    /// Start a server that answers `n` requests with (status, body). Returns base URL and a receiver.
    pub fn serve(n: usize, status: u16, body: String) -> (String, mpsc::Receiver<Seen>) {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
        let addr = listener.local_addr().unwrap();
        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            for _ in 0..n {
                let Ok((stream, _)) = listener.accept() else { return };
                let mut reader = BufReader::new(stream.try_clone().unwrap());
                let mut request_line = String::new();
                reader.read_line(&mut request_line).unwrap();
                let mut headers = Vec::new();
                let mut len = 0usize;
                loop {
                    let mut l = String::new();
                    reader.read_line(&mut l).unwrap();
                    let l = l.trim_end().to_string();
                    if l.is_empty() {
                        break;
                    }
                    if let Some((k, v)) = l.split_once(':') {
                        if k.eq_ignore_ascii_case("content-length") {
                            len = v.trim().parse().unwrap_or(0);
                        }
                        headers.push((k.trim().to_ascii_lowercase(), v.trim().to_string()));
                    }
                }
                let mut buf = vec![0u8; len];
                reader.read_exact(&mut buf).unwrap();
                let mut s = stream;
                let reason = if status == 200 { "OK" } else { "Error" };
                let resp = format!(
                    "HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
                s.write_all(resp.as_bytes()).unwrap();
                let _ = tx.send(Seen {
                    request_line: request_line.trim().to_string(),
                    headers,
                    body: String::from_utf8_lossy(&buf).into_owned(),
                });
            }
        });
        (format!("http://{addr}/v1"), rx)
    }

    /// A Chat Completions response body carrying `text`.
    pub fn completion(text: &str) -> String {
        serde_json::json!({"id": "mock-1", "object": "chat.completion", "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}).to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cfg(base: String, key: Option<&str>) -> OpenAiConfig {
        OpenAiConfig {
            base_url: base,
            model: "test-model".into(),
            api_key: key.map(String::from),
            timeout: Duration::from_secs(10),
        }
    }

    #[test]
    fn openai_client_against_local_mock() {
        let (base, rx) = mock::serve(1, 200, mock::completion("Catalog entry: mammoth tusk."));
        let out = chat(&cfg(base, Some("sk-test")), "sys", "hello").unwrap();
        assert_eq!(out, "Catalog entry: mammoth tusk.");
        let seen = rx.recv().unwrap();
        assert_eq!(seen.request_line, "POST /v1/chat/completions HTTP/1.1");
        assert!(seen.headers.iter().any(|(k, v)| k == "authorization" && v == "Bearer sk-test"));
        let body: Value = serde_json::from_str(&seen.body).unwrap();
        assert_eq!(body["model"], "test-model");
        assert_eq!(body["messages"][0]["role"], "system");
        assert_eq!(body["messages"][1]["content"], "hello");
    }

    #[test]
    fn no_key_sends_no_auth_header() {
        let (base, rx) = mock::serve(1, 200, mock::completion("ok"));
        chat(&cfg(base, None), "s", "u").unwrap();
        assert!(!rx.recv().unwrap().headers.iter().any(|(k, _)| k == "authorization"));
    }

    #[test]
    fn http_errors_and_bad_shapes_are_reported() {
        let (base, _rx) = mock::serve(1, 401, r#"{"error":"bad key"}"#.into());
        let e = chat(&cfg(base, Some("x")), "s", "u").unwrap_err().to_string();
        assert!(e.contains("HTTP 401") && e.contains("bad key"), "{e}");
        let (base, _rx) = mock::serve(1, 200, r#"{"choices":[]}"#.into());
        assert!(chat(&cfg(base, None), "s", "u").is_err());
    }
}
