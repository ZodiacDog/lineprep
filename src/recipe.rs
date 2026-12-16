//! The recipebox/1 recipe format: loading and validation.

use crate::policy;
use crate::template::find_refs;
use crate::utensils;
use anyhow::{anyhow, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Component, Path, PathBuf};

pub const FORMAT: &str = "recipebox/1";
pub const KINDS: &[&str] = &["shortcut", "procedure", "program"];
pub const INGREDIENT_KINDS: &[&str] = &["text", "number", "file", "choice"];
pub const PLATE_FORMATS: &[&str] = &["markdown", "json", "csv"];

fn yes() -> bool {
    true
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Recipe {
    pub format: String,
    pub id: String,
    pub name: String,
    pub version: String,
    pub kind: String,
    pub summary: String,
    #[serde(default)]
    pub authors: Vec<String>,
    #[serde(default)]
    pub license: Option<String>,
    #[serde(default)]
    pub tags: Vec<String>,
    /// Optional system preamble for prompt steps.
    #[serde(default)]
    pub system: Option<String>,
    #[serde(default)]
    pub ingredients: Vec<Ingredient>,
    pub steps: Vec<Step>,
    #[serde(default)]
    pub plating: Plating,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Ingredient {
    pub id: String,
    pub kind: String,
    pub label: String,
    #[serde(default = "yes")]
    pub required: bool,
    #[serde(default)]
    pub unit: Option<String>,
    #[serde(default)]
    pub default: Option<String>,
    #[serde(default)]
    pub choices: Vec<String>,
    #[serde(default)]
    pub help: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Step {
    pub id: String,
    pub kind: String,
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub utensil: Option<String>,
    #[serde(default)]
    pub with: BTreeMap<String, String>,
    #[serde(default)]
    pub prompt: Option<String>,
}

impl Step {
    pub fn display_title(&self) -> String {
        self.title.clone().unwrap_or_else(|| self.id.replace(['_', '-'], " "))
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Plating {
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub formats: Vec<String>,
    #[serde(default)]
    pub default: Option<String>,
}

/// A recipe read from disk, with its prompt bodies loaded.
#[derive(Debug, Clone)]
pub struct LoadedRecipe {
    pub dir: PathBuf,
    pub recipe: Recipe,
    /// step id -> prompt body (Markdown)
    pub prompts: BTreeMap<String, String>,
    /// Problems found while loading prompt files (reported by validate).
    pub load_problems: Vec<String>,
}

impl LoadedRecipe {
    pub fn ingredient(&self, id: &str) -> Option<&Ingredient> {
        self.recipe.ingredients.iter().find(|i| i.id == id)
    }
    pub fn title(&self) -> String {
        self.recipe.plating.title.clone().unwrap_or_else(|| self.recipe.name.clone())
    }
}

/// Is this relative path safe to resolve inside a recipe folder?
pub fn safe_relative(p: &str) -> bool {
    let path = Path::new(p);
    !p.is_empty() && !p.contains('\\') && path.components().all(|c| matches!(c, Component::Normal(_) | Component::CurDir))
}

/// Load recipe.toml and its prompt bodies from a folder.
pub fn load(dir: &Path) -> Result<LoadedRecipe> {
    let manifest = dir.join("recipe.toml");
    let text = std::fs::read_to_string(&manifest).with_context(|| format!("cannot read {}", manifest.display()))?;
    let recipe: Recipe = toml::from_str(&text).with_context(|| format!("{} is not a valid recipe", manifest.display()))?;
    let mut prompts = BTreeMap::new();
    let mut load_problems = Vec::new();
    for s in &recipe.steps {
        if let Some(p) = &s.prompt {
            if !safe_relative(p) {
                load_problems.push(format!(
                    "step '{}': prompt path '{}' must be a relative path inside the recipe folder",
                    s.id, p
                ));
                continue;
            }
            match std::fs::read_to_string(dir.join(p)) {
                Ok(body) => {
                    prompts.insert(s.id.clone(), body);
                }
                Err(e) => load_problems.push(format!("step '{}': cannot read prompt '{}': {e}", s.id, p)),
            }
        }
    }
    Ok(LoadedRecipe {
        dir: dir.to_path_buf(),
        recipe,
        prompts,
        load_problems,
    })
}

fn valid_id(id: &str) -> bool {
    !id.is_empty()
        && id.split('.').all(|seg| {
            !seg.is_empty()
                && seg
                    .chars()
                    .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-' || c == '_')
                && !seg.starts_with('-')
                && !seg.ends_with('-')
        })
}

fn valid_key(id: &str) -> bool {
    !id.is_empty() && id.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_')
}

fn valid_semver(v: &str) -> bool {
    let core = v.split(['-', '+']).next().unwrap_or("");
    let parts: Vec<&str> = core.split('.').collect();
    parts.len() == 3 && parts.iter().all(|p| !p.is_empty() && p.chars().all(|c| c.is_ascii_digit()))
}

/// Validate a loaded recipe. Returns a list of problems; empty means valid.
pub fn validate(lr: &LoadedRecipe) -> Vec<String> {
    let r = &lr.recipe;
    let mut errs = lr.load_problems.clone();
    if r.format != FORMAT {
        errs.push(format!("format is '{}', this reader understands '{FORMAT}'", r.format));
    }
    if !valid_id(&r.id) {
        errs.push(format!("id '{}' must be dotted lowercase segments (a-z, 0-9, -, _)", r.id));
    }
    if !valid_semver(&r.version) {
        errs.push(format!("version '{}' must look like 1.2.3", r.version));
    }
    if !KINDS.contains(&r.kind.as_str()) {
        errs.push(format!("kind '{}' must be one of {KINDS:?}", r.kind));
    }
    if r.name.trim().is_empty() || r.summary.trim().is_empty() {
        errs.push("name and summary must not be empty".into());
    }

    let mut ing_ids = BTreeSet::new();
    let mut file_ids = BTreeSet::new();
    for i in &r.ingredients {
        if !valid_key(&i.id) {
            errs.push(format!("ingredient id '{}' must be lowercase a-z, 0-9, _", i.id));
        }
        if !ing_ids.insert(i.id.clone()) {
            errs.push(format!("duplicate ingredient id '{}'", i.id));
        }
        if !INGREDIENT_KINDS.contains(&i.kind.as_str()) {
            errs.push(format!(
                "ingredient '{}': kind '{}' must be one of {INGREDIENT_KINDS:?}",
                i.id, i.kind
            ));
        }
        if i.kind == "file" {
            file_ids.insert(i.id.clone());
        }
        if i.kind == "choice" {
            if i.choices.is_empty() {
                errs.push(format!("ingredient '{}': choice needs a non-empty choices list", i.id));
            }
            if let Some(d) = &i.default {
                if !i.choices.contains(d) {
                    errs.push(format!("ingredient '{}': default '{d}' is not one of its choices", i.id));
                }
            }
        }
        if i.kind == "number" {
            if let Some(d) = &i.default {
                if d.parse::<f64>().is_err() {
                    errs.push(format!("ingredient '{}': default '{d}' is not a number", i.id));
                }
            }
        }
    }

    if r.steps.is_empty() {
        errs.push("a recipe needs at least one step".into());
    }
    // step id -> kind, for steps seen so far (references may only point backwards)
    let mut earlier: BTreeMap<String, String> = BTreeMap::new();
    for s in &r.steps {
        if !valid_key(&s.id) {
            errs.push(format!("step id '{}' must be lowercase a-z, 0-9, _", s.id));
        }
        if earlier.contains_key(&s.id) {
            errs.push(format!("duplicate step id '{}'", s.id));
        }
        match s.kind.as_str() {
            "utensil" => {
                if s.prompt.is_some() {
                    errs.push(format!("step '{}': a utensil step cannot also have a prompt", s.id));
                }
                match s.utensil.as_deref().map(utensils::spec) {
                    None => errs.push(format!("step '{}': utensil step needs 'utensil'", s.id)),
                    Some(None) => errs.push(format!(
                        "step '{}': unknown utensil '{}' (only the built-in vetted set can run; see 'recipe utensils')",
                        s.id,
                        s.utensil.as_deref().unwrap_or("")
                    )),
                    Some(Some(spec)) => {
                        for a in spec.args {
                            if a.required && !s.with.contains_key(a.name) {
                                errs.push(format!("step '{}': utensil '{}' needs argument '{}'", s.id, spec.name, a.name));
                            }
                        }
                        for k in s.with.keys() {
                            if !spec.args.iter().any(|a| a.name == k) {
                                errs.push(format!("step '{}': utensil '{}' has no argument '{k}'", s.id, spec.name));
                            }
                        }
                    }
                }
                for (k, v) in &s.with {
                    check_refs(
                        &mut errs,
                        &format!("step '{}' argument '{k}'", s.id),
                        v,
                        &ing_ids,
                        &file_ids,
                        &earlier,
                        true,
                    );
                }
            }
            "prompt" => {
                if s.utensil.is_some() || !s.with.is_empty() {
                    errs.push(format!("step '{}': a prompt step cannot have 'utensil' or 'with'", s.id));
                }
                if s.prompt.is_none() {
                    errs.push(format!("step '{}': prompt step needs 'prompt' (a Markdown file)", s.id));
                }
                if let Some(body) = lr.prompts.get(&s.id) {
                    check_refs(
                        &mut errs,
                        &format!("step '{}' prompt", s.id),
                        body,
                        &ing_ids,
                        &file_ids,
                        &earlier,
                        false,
                    );
                }
            }
            other => errs.push(format!("step '{}': kind '{other}' must be 'utensil' or 'prompt'", s.id)),
        }
        earlier.insert(s.id.clone(), s.kind.clone());
    }

    for f in &r.plating.formats {
        if !PLATE_FORMATS.contains(&f.as_str()) {
            errs.push(format!("plating format '{f}' must be one of {PLATE_FORMATS:?}"));
        }
    }
    if let Some(d) = &r.plating.default {
        if !PLATE_FORMATS.contains(&d.as_str()) {
            errs.push(format!("plating default '{d}' must be one of {PLATE_FORMATS:?}"));
        }
    }
    errs
}

fn check_refs(
    errs: &mut Vec<String>,
    whr: &str,
    text: &str,
    ings: &BTreeSet<String>,
    files: &BTreeSet<String>,
    earlier: &BTreeMap<String, String>,
    utensil_arg: bool,
) {
    let refs = match find_refs(text) {
        Ok(r) => r,
        Err(e) => {
            errs.push(format!("{whr}: {e}"));
            return;
        }
    };
    for rf in refs {
        let name = rf.path.join(".");
        let second = rf.path.get(1).map(String::as_str).unwrap_or("");
        let (head, shape) = match rf.path[0].as_str() {
            "ingredients" => (1, rf.path.len() == 2 && ings.contains(second)),
            "files" => (
                2,
                rf.path.len() == 3 && files.contains(second) && ["sha256", "bytes", "path"].contains(&rf.path[2].as_str()),
            ),
            "steps" => (3, true),
            "recipe" => (4, rf.path.len() == 2 && ["id", "name", "version"].contains(&second)),
            _ => (0, false),
        };
        let target = match (head, earlier.get(second)) {
            (3, None) => 0,
            (3, Some(kind)) if kind == "prompt" => 2,
            (3, Some(_)) => 1,
            _ => 0,
        };
        let msg = match policy::ref_check(head, shape as u8, if utensil_arg { 1 } else { 2 }, target) {
            0 => continue,
            1 => format!("{whr}: {{{{{name}}}}} is not a declared ingredient"),
            2 => format!("{whr}: {{{{{name}}}}} must be files.<file ingredient>.sha256|bytes|path"),
            3 => format!("{whr}: {{{{{name}}}}} must refer to an earlier step"),
            4 => format!("{whr}: {{{{{name}}}}} feeds AI output into a utensil; utensil arguments may only use ingredients and earlier utensil results"),
            5 => format!("{whr}: {{{{{name}}}}} must be recipe.id|name|version"),
            _ => format!("{whr}: {{{{{name}}}}} must start with ingredients., files., steps. or recipe."),
        };
        errs.push(msg);
    }
}

/// Find every recipe folder under a cookbooks root (recipe.toml up to 3 levels deep).
pub fn discover(root: &Path) -> Vec<PathBuf> {
    fn walk(dir: &Path, depth: usize, out: &mut Vec<PathBuf>) {
        if dir.join("recipe.toml").is_file() {
            out.push(dir.to_path_buf());
            return;
        }
        if depth == 0 {
            return;
        }
        if let Ok(rd) = std::fs::read_dir(dir) {
            let mut kids: Vec<PathBuf> = rd.filter_map(|e| e.ok()).map(|e| e.path()).filter(|p| p.is_dir()).collect();
            kids.sort();
            for k in kids {
                walk(&k, depth - 1, out);
            }
        }
    }
    let mut out = Vec::new();
    walk(root, 3, &mut out);
    out
}

/// Resolve a recipe argument: a folder path, or an id found under the cookbooks root.
pub fn resolve(arg: &str, cookbooks: &Path) -> Result<LoadedRecipe> {
    let p = Path::new(arg);
    if p.join("recipe.toml").is_file() {
        return load(p);
    }
    for dir in discover(cookbooks) {
        if let Ok(lr) = load(&dir) {
            if lr.recipe.id == arg {
                return Ok(lr);
            }
        }
    }
    Err(anyhow!(
        "no recipe '{arg}' (not a folder with recipe.toml, and no id match under {})",
        cookbooks.display()
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn write_recipe(dir: &Path, toml_text: &str, prompts: &[(&str, &str)]) {
        std::fs::create_dir_all(dir.join("steps")).unwrap();
        std::fs::write(dir.join("recipe.toml"), toml_text).unwrap();
        for (p, body) in prompts {
            std::fs::write(dir.join(p), body).unwrap();
        }
    }

    const GOOD: &str = r#"
format = "recipebox/1"
id = "test.hash-it"
name = "Hash it"
version = "0.1.0"
kind = "shortcut"
summary = "Hash a file and describe it."
[[ingredients]]
id = "file"
kind = "file"
label = "A file"
[[steps]]
id = "hash"
kind = "utensil"
utensil = "hash.sha256"
with = { path = "{{ingredients.file}}" }
[[steps]]
id = "describe"
kind = "prompt"
prompt = "steps/describe.md"
"#;

    #[test]
    fn good_recipe_validates() {
        let d = tempfile::tempdir().unwrap();
        write_recipe(
            d.path(),
            GOOD,
            &[("steps/describe.md", "Hash: {{steps.hash.sha256}} of {{files.file.sha256}}")],
        );
        let lr = load(d.path()).unwrap();
        assert_eq!(validate(&lr), Vec::<String>::new());
    }

    #[test]
    fn unknown_utensil_is_rejected() {
        let d = tempfile::tempdir().unwrap();
        let t = GOOD.replace("hash.sha256", "shell.run");
        write_recipe(d.path(), &t, &[("steps/describe.md", "x")]);
        let errs = validate(&load(d.path()).unwrap());
        assert!(errs.iter().any(|e| e.contains("unknown utensil 'shell.run'")), "{errs:?}");
    }

    #[test]
    fn ai_output_cannot_feed_a_utensil() {
        let d = tempfile::tempdir().unwrap();
        let extra = r#"
[[steps]]
id = "again"
kind = "utensil"
utensil = "hash.sha256"
with = { path = "{{steps.describe}}" }
"#;
        let t = format!("{GOOD}{extra}");
        write_recipe(d.path(), &t, &[("steps/describe.md", "x")]);
        let errs = validate(&load(d.path()).unwrap());
        assert!(errs.iter().any(|e| e.contains("feeds AI output into a utensil")), "{errs:?}");
    }

    #[test]
    fn prompt_path_traversal_and_bad_format_are_rejected() {
        let d = tempfile::tempdir().unwrap();
        let t = GOOD
            .replace("steps/describe.md", "../../etc/passwd")
            .replace("recipebox/1", "recipebox/9");
        write_recipe(d.path(), &t, &[]);
        let errs = validate(&load(d.path()).unwrap());
        assert!(errs.iter().any(|e| e.contains("relative path inside")), "{errs:?}");
        assert!(errs.iter().any(|e| e.contains("recipebox/9")), "{errs:?}");
    }

    #[test]
    fn forward_and_unknown_refs_are_rejected() {
        let d = tempfile::tempdir().unwrap();
        write_recipe(
            d.path(),
            GOOD,
            &[("steps/describe.md", "{{steps.later}} {{ingredients.nope}} {{weird.x}}")],
        );
        let errs = validate(&load(d.path()).unwrap());
        assert_eq!(errs.len(), 3, "{errs:?}");
    }

    #[test]
    fn unknown_fields_are_rejected_at_load() {
        let d = tempfile::tempdir().unwrap();
        let t = GOOD.replace(r#"kind = "shortcut""#, "kind = \"shortcut\"\nrun_script = \"rm -rf /\"");
        write_recipe(d.path(), &t, &[]);
        assert!(load(d.path()).is_err());
    }
}
