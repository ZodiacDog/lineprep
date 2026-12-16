//! The cook engine: runs a recipe's steps in order inside a kitchen session.

use crate::backend::{self, Backend};
use crate::policy;
use crate::recipe::{self, LoadedRecipe};
use crate::template::{self, FENCE_RULE};
use crate::utensils;
use crate::util::{now_utc, sha256_file, sha256_hex};
use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

pub const SESSION_FORMAT: &str = "recipebox-session/1";
pub const DISH_FORMAT: &str = "recipebox-dish/1";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Session {
    pub format: String,
    pub id: String,
    pub recipe_dir: String,
    pub recipe_id: String,
    pub recipe_version: String,
    pub backend: String,
    pub model: Option<String>,
    pub started_at: String,
    pub finished_at: Option<String>,
    /// "cooking", "waiting" (on a pasted answer) or "done"
    pub status: String,
    pub waiting_on: Option<String>,
    /// Display values used in templates.
    pub ingredients: BTreeMap<String, Value>,
    /// File ingredients: path, sha256, bytes.
    pub files: BTreeMap<String, Value>,
    /// step id -> output
    pub outputs: BTreeMap<String, Value>,
    pub log: Vec<String>,
}

/// Where cooking stopped.
#[derive(Debug, PartialEq)]
pub enum Outcome {
    Done,
    /// Manual mode: paste the prompt file into an AI, then answer this step.
    Waiting {
        step: String,
        prompt_file: PathBuf,
    },
}

pub struct Kitchen {
    pub root: PathBuf,
}

impl Kitchen {
    pub fn new(root: impl Into<PathBuf>) -> Self {
        Self { root: root.into() }
    }
    pub fn session_dir(&self, id: &str) -> PathBuf {
        self.root.join(id)
    }
    pub fn load(&self, id_or_path: &str) -> Result<(Session, PathBuf)> {
        let p = Path::new(id_or_path);
        let dir = if p.join("state.json").is_file() {
            p.to_path_buf()
        } else {
            self.session_dir(id_or_path)
        };
        let text = std::fs::read_to_string(dir.join("state.json"))
            .with_context(|| format!("no kitchen session '{id_or_path}' in {}", self.root.display()))?;
        let s: Session = serde_json::from_str(&text)?;
        if s.format != SESSION_FORMAT {
            bail!("session format '{}' is not {SESSION_FORMAT}", s.format);
        }
        Ok((s, dir))
    }
    fn save(&self, s: &Session, dir: &Path) -> Result<()> {
        std::fs::create_dir_all(dir)?;
        let tmp = dir.join("state.json.tmp");
        std::fs::write(&tmp, serde_json::to_string_pretty(s)?)?;
        std::fs::rename(tmp, dir.join("state.json"))?;
        Ok(())
    }
}

/// Check and convert user-supplied ingredient values.
pub fn prepare_ingredients(
    lr: &LoadedRecipe,
    given: &BTreeMap<String, String>,
) -> Result<(BTreeMap<String, Value>, BTreeMap<String, Value>)> {
    for k in given.keys() {
        if lr.ingredient(k).is_none() {
            let known: Vec<&str> = lr.recipe.ingredients.iter().map(|i| i.id.as_str()).collect();
            bail!("'{k}' is not an ingredient of {} (ingredients: {})", lr.recipe.id, known.join(", "));
        }
    }
    let mut vals = BTreeMap::new();
    let mut files = BTreeMap::new();
    for ing in &lr.recipe.ingredients {
        let v = given.get(&ing.id).cloned().or_else(|| ing.default.clone()).unwrap_or_default();
        let v = v.trim().to_string();
        if v.is_empty() {
            if ing.required {
                bail!(
                    "missing required ingredient '{}' ({}). Pass --set {}=...",
                    ing.id,
                    ing.label,
                    ing.id
                );
            }
            vals.insert(ing.id.clone(), json!(""));
            continue;
        }
        match ing.kind.as_str() {
            "number" => {
                let n: f64 = v
                    .parse()
                    .map_err(|_| anyhow!("ingredient '{}' must be a number, got '{v}'", ing.id))?;
                if !n.is_finite() {
                    bail!("ingredient '{}' must be finite", ing.id);
                }
            }
            "choice" => {
                if !ing.choices.contains(&v) {
                    bail!("ingredient '{}' must be one of {:?}, got '{v}'", ing.id, ing.choices);
                }
            }
            "file" => {
                let (h, n) = sha256_file(Path::new(&v)).with_context(|| format!("ingredient '{}'", ing.id))?;
                files.insert(ing.id.clone(), json!({"path": v, "sha256": h, "bytes": n}));
            }
            _ => {}
        }
        vals.insert(ing.id.clone(), json!(v));
    }
    Ok((vals, files))
}

fn context(lr: &LoadedRecipe, s: &Session) -> Value {
    json!({
        "ingredients": s.ingredients,
        "files": s.files,
        "steps": s.outputs,
        "recipe": {"id": lr.recipe.id, "name": lr.recipe.name, "version": lr.recipe.version},
    })
}

/// The system message for prompt steps.
pub fn system_message(lr: &LoadedRecipe) -> String {
    let mut s = format!(
        "You are carrying out step-by-step instructions from the recipe \"{}\" (id {}, version {}).",
        lr.recipe.name, lr.recipe.id, lr.recipe.version
    );
    if let Some(sys) = &lr.recipe.system {
        s.push_str("\n\n");
        s.push_str(sys.trim());
    }
    s.push_str("\n\n");
    s.push_str(FENCE_RULE);
    s
}

/// The full text a user pastes into an AI in manual mode (system + step prompt).
pub fn manual_prompt(lr: &LoadedRecipe, step_title: &str, body: &str) -> String {
    format!("{}\n\n---\n\n## Step: {step_title}\n\n{}\n", system_message(lr), body.trim())
}

/// Start cooking.
pub fn start(kitchen: &Kitchen, lr: &LoadedRecipe, given: &BTreeMap<String, String>, backend: &Backend) -> Result<(Session, Outcome)> {
    let errs = recipe::validate(lr);
    if !errs.is_empty() {
        bail!("recipe {} is not valid:\n  - {}", lr.recipe.id, errs.join("\n  - "));
    }
    let (ingredients, files) = prepare_ingredients(lr, given)?;
    let started = now_utc();
    let id = match crate::util::fixed_clock() {
        Some(t) => {
            let stamp = chrono::DateTime::parse_from_rfc3339(&t)?.with_timezone(&chrono::Utc);
            let digest = sha256_hex(format!("{}\n{}", lr.recipe.id, crate::util::canonical_json(&json!(ingredients))).as_bytes());
            format!("{}-{}", stamp.format("%Y%m%d-%H%M%S"), &digest[..6])
        }
        None => {
            let nonce = sha256_hex(format!("{}{:?}{}", lr.recipe.id, std::time::SystemTime::now(), std::process::id()).as_bytes());
            format!("{}-{}", chrono::Utc::now().format("%Y%m%d-%H%M%S"), &nonce[..6])
        }
    };
    if kitchen.session_dir(&id).exists() {
        bail!("kitchen session {id} already exists");
    }
    let s = Session {
        format: SESSION_FORMAT.into(),
        id: id.clone(),
        recipe_dir: std::fs::canonicalize(&lr.dir)?.display().to_string(),
        recipe_id: lr.recipe.id.clone(),
        recipe_version: lr.recipe.version.clone(),
        backend: backend.name().into(),
        model: backend.model(),
        started_at: started,
        finished_at: None,
        status: "cooking".into(),
        waiting_on: None,
        ingredients,
        files,
        outputs: BTreeMap::new(),
        log: vec![],
    };
    let dir = kitchen.session_dir(&id);
    kitchen.save(&s, &dir)?;
    run(kitchen, lr, s, backend)
}

/// Record a pasted answer for the step being waited on, then keep cooking.
pub fn answer(kitchen: &Kitchen, session: &str, step: &str, text: &str, backend: &Backend) -> Result<(Session, Outcome)> {
    let (mut s, dir) = kitchen.load(session)?;
    if s.waiting_on.as_deref() != Some(step) {
        bail!(
            "session {} is not waiting on step '{step}' (waiting on: {})",
            s.id,
            s.waiting_on.as_deref().unwrap_or("nothing")
        );
    }
    if text.trim().is_empty() {
        bail!("the answer is empty");
    }
    std::fs::create_dir_all(dir.join("answers"))?;
    std::fs::write(dir.join("answers").join(format!("{step}.md")), text)?;
    s.outputs.insert(step.into(), json!(text.trim()));
    s.log.push(format!("{} step {step}: answer pasted in (manual)", now_utc()));
    s.status = "cooking".into();
    s.waiting_on = None;
    kitchen.save(&s, &dir)?;
    let lr = recipe::load(Path::new(&s.recipe_dir))?;
    run(kitchen, &lr, s, backend)
}

/// Continue a session (e.g. after fixing a network error).
pub fn resume(kitchen: &Kitchen, session: &str, backend: &Backend) -> Result<(Session, Outcome)> {
    let (s, _) = kitchen.load(session)?;
    let lr = recipe::load(Path::new(&s.recipe_dir))?;
    run(kitchen, &lr, s, backend)
}

fn run(kitchen: &Kitchen, lr: &LoadedRecipe, mut s: Session, backend: &Backend) -> Result<(Session, Outcome)> {
    let dir = kitchen.session_dir(&s.id);
    if lr.recipe.version != s.recipe_version {
        bail!(
            "recipe changed from version {} to {} since this session started",
            s.recipe_version,
            lr.recipe.version
        );
    }
    for step in &lr.recipe.steps {
        let kind = match step.kind.as_str() {
            "utensil" => 1,
            "prompt" => 2,
            _ => 0,
        };
        let be = match backend {
            Backend::Manual => 1,
            Backend::OpenAi(_) => 2,
        };
        let action = policy::step_action(kind, be, s.outputs.contains_key(&step.id) as u8);
        if action == 0 {
            continue;
        }
        let ctx = context(lr, &s);
        match action {
            1 => {
                let name = step.utensil.as_deref().unwrap_or_default();
                let mut args = BTreeMap::new();
                for (k, v) in &step.with {
                    args.insert(
                        k.clone(),
                        template::render_plain(v, &ctx).with_context(|| format!("step '{}'", step.id))?,
                    );
                }
                let out = utensils::run(name, &args).with_context(|| format!("step '{}' ({name})", step.id))?;
                s.log.push(format!("{} step {}: utensil {name} ok", now_utc(), step.id));
                s.outputs.insert(step.id.clone(), out);
                kitchen.save(&s, &dir)?;
            }
            2 | 3 => {
                let body = lr
                    .prompts
                    .get(&step.id)
                    .ok_or_else(|| anyhow!("prompt for step '{}' not loaded", step.id))?;
                let rendered = template::render_prompt(body, &ctx).with_context(|| format!("step '{}'", step.id))?;
                match backend {
                    Backend::Manual => {
                        let pdir = dir.join("prompts");
                        std::fs::create_dir_all(&pdir)?;
                        let pf = pdir.join(format!("{}.md", step.id));
                        std::fs::write(&pf, manual_prompt(lr, &step.display_title(), &rendered))?;
                        s.status = "waiting".into();
                        s.waiting_on = Some(step.id.clone());
                        s.log
                            .push(format!("{} step {}: prompt written for manual paste", now_utc(), step.id));
                        kitchen.save(&s, &dir)?;
                        return Ok((
                            s,
                            Outcome::Waiting {
                                step: step.id.clone(),
                                prompt_file: pf,
                            },
                        ));
                    }
                    Backend::OpenAi(cfg) => {
                        let user = format!("## Step: {}\n\n{}", step.display_title(), rendered.trim());
                        let text = backend::chat(cfg, &system_message(lr), &user).with_context(|| format!("step '{}'", step.id))?;
                        s.log.push(format!(
                            "{} step {}: answered by {} ({})",
                            now_utc(),
                            step.id,
                            backend.name(),
                            cfg.model
                        ));
                        s.outputs.insert(step.id.clone(), json!(text.trim()));
                        s.backend = backend.name().into();
                        s.model = Some(cfg.model.clone());
                        kitchen.save(&s, &dir)?;
                    }
                }
            }
            _ => bail!("unknown step kind '{}'", step.kind),
        }
    }
    s.status = "done".into();
    s.waiting_on = None;
    if s.finished_at.is_none() {
        s.finished_at = Some(now_utc());
    }
    kitchen.save(&s, &dir)?;
    std::fs::write(dir.join("dish.json"), serde_json::to_string_pretty(&dish(lr, &s))?)?;
    Ok((s, Outcome::Done))
}

/// Build the dish: everything the session produced, with provenance.
pub fn dish(lr: &LoadedRecipe, s: &Session) -> Value {
    let steps: Vec<Value> = lr
        .recipe
        .steps
        .iter()
        .map(|st| {
            let mut m = Map::new();
            m.insert("id".into(), json!(st.id));
            m.insert("title".into(), json!(st.display_title()));
            m.insert("kind".into(), json!(st.kind));
            if let Some(u) = &st.utensil {
                m.insert("utensil".into(), json!(u));
            }
            m.insert("output".into(), s.outputs.get(&st.id).cloned().unwrap_or(Value::Null));
            Value::Object(m)
        })
        .collect();
    json!({
        "format": DISH_FORMAT,
        "title": lr.title(),
        "recipe": {"id": lr.recipe.id, "name": lr.recipe.name, "version": lr.recipe.version},
        "session": s.id,
        "status": s.status,
        "started_at": s.started_at,
        "finished_at": s.finished_at,
        "backend": s.backend,
        "model": s.model,
        "ingredients": s.ingredients,
        "files": s.files,
        "steps": steps,
        "made_with": crate::TOOL_VERSION,
    })
}
