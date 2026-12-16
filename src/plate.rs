//! Plating: serve a dish as Markdown, JSON or CSV to a folder of the user's choosing.

use crate::template::value_text;
use anyhow::{bail, Result};
use serde_json::Value;
use std::path::{Path, PathBuf};

/// Quote one CSV field (RFC 4180).
pub fn csv_field(s: &str) -> String {
    if s.contains([',', '"', '\n', '\r']) {
        format!("\"{}\"", s.replace('"', "\"\""))
    } else {
        s.to_string()
    }
}

fn flatten(prefix: &str, v: &Value, out: &mut Vec<(String, String)>) {
    match v {
        Value::Object(m) if !m.is_empty() => {
            for (k, x) in m {
                flatten(&if prefix.is_empty() { k.clone() } else { format!("{prefix}.{k}") }, x, out);
            }
        }
        Value::Array(a) if !a.is_empty() => {
            for (i, x) in a.iter().enumerate() {
                flatten(&format!("{prefix}.{i}"), x, out);
            }
        }
        other => out.push((prefix.to_string(), value_text(other))),
    }
}

/// CSV with one row per leaf value: section, key, value.
pub fn to_csv(dish: &Value) -> String {
    let mut s = String::from("section,key,value\n");
    let mut row = |sec: &str, key: &str, val: &str| {
        s.push_str(&format!("{},{},{}\n", csv_field(sec), csv_field(key), csv_field(val)));
    };
    for k in ["title", "session", "started_at", "finished_at", "backend", "model", "made_with"] {
        row("meta", k, &value_text(&dish[k]));
    }
    for k in ["id", "name", "version"] {
        row("meta", &format!("recipe.{k}"), &value_text(&dish["recipe"][k]));
    }
    let mut leaves = Vec::new();
    flatten("", &dish["ingredients"], &mut leaves);
    for (k, v) in leaves.drain(..) {
        row("ingredient", &k, &v);
    }
    flatten("", &dish["files"], &mut leaves);
    for (k, v) in leaves.drain(..) {
        row("file", &k, &v);
    }
    if let Some(steps) = dish["steps"].as_array() {
        for st in steps {
            let id = st["id"].as_str().unwrap_or("");
            flatten("", &st["output"], &mut leaves);
            for (k, v) in leaves.drain(..) {
                row(&format!("step:{id}"), if k.is_empty() { "output" } else { &k }, &v);
            }
        }
    }
    s
}

/// Markdown rendering for people.
pub fn to_markdown(dish: &Value) -> String {
    let mut m = format!("# {}\n\n", value_text(&dish["title"]));
    m.push_str("| | |\n|---|---|\n");
    m.push_str(&format!(
        "| Recipe | {} (`{}` v{}) |\n",
        value_text(&dish["recipe"]["name"]),
        value_text(&dish["recipe"]["id"]),
        value_text(&dish["recipe"]["version"])
    ));
    m.push_str(&format!(
        "| Session | {} |\n| Started | {} |\n| Finished | {} |\n",
        value_text(&dish["session"]),
        value_text(&dish["started_at"]),
        value_text(&dish["finished_at"])
    ));
    let model = value_text(&dish["model"]);
    m.push_str(&format!(
        "| AI backend | {}{} |\n",
        value_text(&dish["backend"]),
        if model.is_empty() { String::new() } else { format!(" ({model})") }
    ));
    m.push_str(&format!("| Made with | {} |\n\n", value_text(&dish["made_with"])));
    m.push_str("## Ingredients\n\n| Ingredient | Value |\n|---|---|\n");
    if let Some(o) = dish["ingredients"].as_object() {
        for (k, v) in o {
            let mut val = value_text(v).replace('|', "\\|").replace('\n', " ");
            if let Some(h) = dish["files"][k]["sha256"].as_str() {
                val.push_str(&format!(" (SHA-256 `{h}`)"));
            }
            m.push_str(&format!("| {k} | {val} |\n"));
        }
    }
    if let Some(steps) = dish["steps"].as_array() {
        for (i, st) in steps.iter().enumerate() {
            let tool = st["utensil"]
                .as_str()
                .map(|u| format!(" — utensil `{u}`"))
                .unwrap_or_else(|| " — AI step".into());
            m.push_str(&format!("\n## {}. {}{}\n\n", i + 1, value_text(&st["title"]), tool));
            match &st["output"] {
                Value::String(t) => {
                    m.push_str(t.trim());
                    m.push('\n');
                }
                Value::Null => m.push_str("_(not cooked yet)_\n"),
                other => m.push_str(&format!(
                    "```json\n{}\n```\n",
                    serde_json::to_string_pretty(other).unwrap_or_default()
                )),
            }
        }
    }
    m
}

pub fn render(dish: &Value, format: &str) -> Result<(String, &'static str)> {
    Ok(match format {
        "markdown" | "md" => (to_markdown(dish), "md"),
        "json" => (serde_json::to_string_pretty(dish)? + "\n", "json"),
        "csv" => (to_csv(dish), "csv"),
        other => bail!("unknown plating format '{other}' (markdown, json, csv)"),
    })
}

/// Serve the dish to a folder. Refuses to overwrite unless `force`.
pub fn serve(dish: &Value, to: &Path, format: &str, force: bool) -> Result<PathBuf> {
    let (text, ext) = render(dish, format)?;
    std::fs::create_dir_all(to)?;
    let stem = format!(
        "{}-{}",
        value_text(&dish["recipe"]["id"]).replace('.', "_"),
        value_text(&dish["session"])
    );
    let path = to.join(format!("{stem}.{ext}"));
    if path.exists() && !force {
        bail!("{} already exists (use --force to replace it)", path.display());
    }
    std::fs::write(&path, text)?;
    Ok(path)
}

/// Ledger entries as CSV, one row per find.
pub fn ledger_csv(entries: &[Value]) -> String {
    let cols = [
        "find_id",
        "description",
        "depth_m",
        "layer",
        "lat",
        "lon",
        "photo",
        "photo_sha256",
        "finder",
        "notes",
    ];
    let mut s = String::from("seq,recorded_at");
    for c in cols {
        s.push(',');
        s.push_str(c);
    }
    s.push_str(",prev,hash\n");
    for e in entries {
        let mut row = vec![value_text(&e["seq"]), value_text(&e["recorded_at"])];
        row.extend(cols.iter().map(|c| value_text(&e["payload"][c])));
        row.push(value_text(&e["prev"]));
        row.push(value_text(&e["hash"]));
        s.push_str(&row.iter().map(|x| csv_field(x)).collect::<Vec<_>>().join(","));
        s.push('\n');
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn sample() -> Value {
        json!({"title": "Find record", "recipe": {"id": "t.r", "name": "R", "version": "0.1.0"}, "session": "s1",
               "ingredients": {"notes": "tusk, \"blue\" feather\nline 2"}, "files": {},
               "steps": [{"id": "a", "title": "A", "kind": "utensil", "utensil": "units.length", "output": {"result": 3.048}},
                         {"id": "b", "title": "B", "kind": "prompt", "output": "Draft text"}]})
    }

    #[test]
    fn csv_quotes_commas_quotes_and_newlines() {
        assert_eq!(csv_field("plain"), "plain");
        assert_eq!(csv_field("a,b"), "\"a,b\"");
        assert_eq!(csv_field("say \"hi\""), "\"say \"\"hi\"\"\"");
        let c = to_csv(&sample());
        assert!(c.contains("ingredient,notes,\"tusk, \"\"blue\"\" feather\nline 2\""));
        assert!(c.contains("step:a,result,3.048"));
        assert!(c.contains("step:b,output,Draft text"));
    }

    #[test]
    fn markdown_and_serve() {
        let md = to_markdown(&sample());
        assert!(md.starts_with("# Find record"));
        assert!(md.contains("## 2. B — AI step"));
        let d = tempfile::tempdir().unwrap();
        let p = serve(&sample(), d.path(), "json", false).unwrap();
        assert!(p.ends_with("t_r-s1.json"));
        assert!(serve(&sample(), d.path(), "json", false).is_err());
        assert!(serve(&sample(), d.path(), "json", true).is_ok());
    }
}
