//! `recipe` — the Recipe Box command line.
//! Created by Michael L. McKnight (ML) / ML Innovations Research Lab. Contributor: Korg (AI assistant).

use anyhow::{anyhow, bail, Context, Result};
use clap::{Parser, Subcommand};
use recipebox::backend::{Backend, OpenAiConfig};
use recipebox::cook::{self, Kitchen, Outcome, Session};
use recipebox::{bundle, export, ledger, plate, recipe, utensils};
use std::collections::BTreeMap;
use std::io::Read;
use std::path::{Path, PathBuf};

#[derive(Parser)]
#[command(
    name = "recipe",
    version,
    about = "Recipe Box: portable prompt recipes with vetted exact tools, for any AI."
)]
struct Cli {
    /// Folder holding cookbooks (default: $RECIPE_PATH or ./cookbooks)
    #[arg(long, global = true)]
    cookbooks: Option<PathBuf>,
    /// Kitchen folder for cooking sessions (default: $RECIPE_KITCHEN or ./kitchen)
    #[arg(long, global = true)]
    kitchen: Option<PathBuf>,
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// List recipes in the cookbooks folder
    List,
    /// Show a recipe's ingredients and steps
    Show { recipe: String },
    /// Validate one recipe, or all of them
    Validate {
        recipe: Option<String>,
        #[arg(long)]
        all: bool,
    },
    /// List the built-in utensils
    Utensils,
    /// Cook a recipe
    Cook {
        recipe: String,
        /// Ingredient value, repeatable: --set depth=2.5
        #[arg(long = "set", value_name = "KEY=VALUE")]
        set: Vec<String>,
        /// TOML file of ingredient values (key = "value")
        #[arg(long)]
        ingredients: Option<PathBuf>,
        /// manual (copy/paste, default) or openai (OpenAI-compatible endpoint from env)
        #[arg(long, default_value = "manual")]
        backend: String,
    },
    /// Paste an AI's answer for the step a session is waiting on, then keep cooking
    Answer {
        session: String,
        #[arg(long)]
        step: String,
        /// File with the answer (default: read standard input)
        #[arg(long)]
        file: Option<PathBuf>,
        #[arg(long, default_value = "manual")]
        backend: String,
    },
    /// Continue a session
    Resume {
        session: String,
        #[arg(long, default_value = "manual")]
        backend: String,
    },
    /// Serve a finished dish to a folder
    Plate {
        session: String,
        #[arg(long)]
        to: PathBuf,
        /// markdown, json, csv, or all (default: the recipe's plating default)
        #[arg(long)]
        format: Option<String>,
        #[arg(long)]
        force: bool,
    },
    /// Pack a recipe (and optionally a dish) into one shareable .recipebox file
    Pack {
        recipe: String,
        #[arg(long)]
        out: PathBuf,
        /// Include this finished session's dish
        #[arg(long)]
        dish: Option<String>,
        /// Extra file to include with the dish (repeatable), e.g. the find ledger
        #[arg(long = "include")]
        include: Vec<PathBuf>,
    },
    /// Verify and unpack a .recipebox file
    Unpack {
        bundle: PathBuf,
        #[arg(long)]
        to: PathBuf,
        /// The manifest SHA-256 the sender told you
        #[arg(long)]
        expect: Option<String>,
        #[arg(long)]
        force: bool,
    },
    /// Export a recipe for another AI system: skill (SKILL.md), prompt, cursor
    Export {
        recipe: String,
        #[arg(long)]
        to: String,
        #[arg(long)]
        out: PathBuf,
        #[arg(long)]
        force: bool,
    },
    /// Run one built-in utensil directly and print its result as JSON
    Utensil {
        name: String,
        /// Argument, repeatable: --arg value=10
        #[arg(long = "arg", value_name = "KEY=VALUE")]
        args: Vec<String>,
    },
    /// Print every case of every decision policy as JSON lines (for cross-language checks)
    #[command(hide = true)]
    PolicyTable,
    /// Work with a find ledger directly
    Ledger {
        #[command(subcommand)]
        op: LedgerOp,
    },
}

#[derive(Subcommand)]
enum LedgerOp {
    /// Verify every link (exit code 1 if broken)
    Verify {
        ledger: PathBuf,
        #[arg(long)]
        photos_root: Option<PathBuf>,
    },
    /// Print entries
    Show { ledger: PathBuf },
    /// Print entries as CSV
    Csv { ledger: PathBuf },
}

fn backend(name: &str) -> Result<Backend> {
    match name {
        "manual" => Ok(Backend::Manual),
        "openai" | "openai-compatible" => Ok(Backend::OpenAi(OpenAiConfig::from_env()?)),
        other => bail!("unknown backend '{other}' (manual, openai)"),
    }
}

fn report(kitchen: &Kitchen, s: &Session, o: &Outcome) {
    match o {
        Outcome::Done => {
            println!("Cooked: session {} is done ({} steps).", s.id, s.outputs.len());
            println!("Dish: {}", kitchen.session_dir(&s.id).join("dish.json").display());
            println!(
                "Serve it with: recipe plate {} --to <folder> [--format markdown|json|csv|all]",
                s.id
            );
        }
        Outcome::Waiting { step, prompt_file } => {
            println!("Waiting for an AI answer on step '{step}' (session {}).", s.id);
            println!("1. Open {} and paste it into any AI chat.", prompt_file.display());
            println!("2. Save the AI's reply to a file, then run:");
            println!("   recipe answer {} --step {step} --file <reply.md>", s.id);
        }
    }
    for (id, out) in &s.outputs {
        if let (Some(h), true) = (out.get("head").and_then(|h| h.as_str()), out.get("entry").is_some()) {
            println!("Ledger head after step '{id}': {h}  (write this down somewhere the ledger's writer can't change)");
        }
        if out.get("ok").and_then(|v| v.as_bool()) == Some(false) {
            println!("WARNING: step '{id}' reports problems: {}", out["problems"]);
        }
    }
}

fn main() {
    if let Err(e) = real_main() {
        eprintln!("error: {e:#}");
        std::process::exit(2);
    }
}

fn real_main() -> Result<()> {
    let cli = Cli::parse();
    let books = cli
        .cookbooks
        .clone()
        .or_else(|| std::env::var_os("RECIPE_PATH").map(PathBuf::from))
        .unwrap_or_else(|| PathBuf::from("cookbooks"));
    let kitchen = Kitchen::new(
        cli.kitchen
            .clone()
            .or_else(|| std::env::var_os("RECIPE_KITCHEN").map(PathBuf::from))
            .unwrap_or_else(|| PathBuf::from("kitchen")),
    );
    match cli.cmd {
        Cmd::List => {
            let dirs = recipe::discover(&books);
            if dirs.is_empty() {
                println!("No recipes under {}", books.display());
            }
            for d in dirs {
                match recipe::load(&d) {
                    Ok(lr) => println!(
                        "{:<34} v{:<7} {:<10} {}",
                        lr.recipe.id, lr.recipe.version, lr.recipe.kind, lr.recipe.name
                    ),
                    Err(e) => println!("{:<34} (cannot load: {e:#})", d.display()),
                }
            }
        }
        Cmd::Show { recipe: r } => {
            let lr = recipe::resolve(&r, &books)?;
            let x = &lr.recipe;
            println!("{} — {} (v{}, {})\n{}\n", x.id, x.name, x.version, x.kind, x.summary);
            println!("Authors: {}", x.authors.join("; "));
            println!("\nIngredients:");
            for i in &x.ingredients {
                println!(
                    "  {:<14} {:<7} {}{}{}",
                    i.id,
                    i.kind,
                    if i.required { "" } else { "(optional) " },
                    i.label,
                    i.default.as_ref().map(|d| format!(" [default: {d}]")).unwrap_or_default()
                );
            }
            println!("\nSteps:");
            for (n, s) in x.steps.iter().enumerate() {
                let what = s
                    .utensil
                    .clone()
                    .map(|u| format!("utensil {u}"))
                    .unwrap_or_else(|| format!("prompt {}", s.prompt.clone().unwrap_or_default()));
                println!("  {}. {:<14} {:<40} {}", n + 1, s.id, s.display_title(), what);
            }
        }
        Cmd::Validate { recipe: r, all } => {
            let dirs: Vec<PathBuf> = match (r, all) {
                (Some(r), false) => vec![recipe::resolve(&r, &books)?.dir],
                (None, true) => recipe::discover(&books),
                _ => bail!("give a recipe or --all"),
            };
            let mut bad = 0;
            for d in &dirs {
                match recipe::load(d) {
                    Ok(lr) => {
                        let errs = recipe::validate(&lr);
                        if errs.is_empty() {
                            println!("OK   {}", lr.recipe.id);
                        } else {
                            bad += 1;
                            println!("FAIL {}", lr.recipe.id);
                            for e in errs {
                                println!("     - {e}");
                            }
                        }
                    }
                    Err(e) => {
                        bad += 1;
                        println!("FAIL {}: {e:#}", d.display());
                    }
                }
            }
            println!("{} recipe(s), {} valid, {} invalid", dirs.len(), dirs.len() - bad, bad);
            if bad > 0 {
                std::process::exit(1);
            }
        }
        Cmd::Utensils => {
            println!("Built-in utensils (the only code a recipe can run):");
            for u in utensils::CATALOG {
                println!("\n{}\n  {}", u.name, u.summary);
                for a in u.args {
                    println!("    {:<18} {} {}", a.name, if a.required { "required" } else { "optional" }, a.help);
                }
            }
        }
        Cmd::Cook {
            recipe: r,
            set,
            ingredients,
            backend: b,
        } => {
            let lr = recipe::resolve(&r, &books)?;
            let mut given = BTreeMap::new();
            if let Some(p) = ingredients {
                let t: toml::Table =
                    toml::from_str(&std::fs::read_to_string(&p)?).with_context(|| format!("{} is not valid TOML", p.display()))?;
                for (k, v) in t {
                    let s = match v {
                        toml::Value::String(s) => s,
                        other => other.to_string(),
                    };
                    given.insert(k, s);
                }
            }
            for kv in set {
                let (k, v) = kv.split_once('=').ok_or_else(|| anyhow!("--set needs KEY=VALUE, got '{kv}'"))?;
                given.insert(k.trim().to_string(), v.to_string());
            }
            let be = backend(&b)?;
            let (s, o) = cook::start(&kitchen, &lr, &given, &be)?;
            report(&kitchen, &s, &o);
        }
        Cmd::Answer {
            session,
            step,
            file,
            backend: b,
        } => {
            let text = match file {
                Some(f) => std::fs::read_to_string(&f).with_context(|| format!("cannot read {}", f.display()))?,
                None => {
                    let mut t = String::new();
                    std::io::stdin().read_to_string(&mut t)?;
                    t
                }
            };
            let (s, o) = cook::answer(&kitchen, &session, &step, &text, &backend(&b)?)?;
            report(&kitchen, &s, &o);
        }
        Cmd::Resume { session, backend: b } => {
            let (s, o) = cook::resume(&kitchen, &session, &backend(&b)?)?;
            report(&kitchen, &s, &o);
        }
        Cmd::Plate {
            session,
            to,
            format,
            force,
        } => {
            let (s, _) = kitchen.load(&session)?;
            if s.status != "done" {
                bail!("session {} is not finished yet (status: {})", s.id, s.status);
            }
            let lr = recipe::load(Path::new(&s.recipe_dir))?;
            let dish = cook::dish(&lr, &s);
            let fmt = format.or(lr.recipe.plating.default.clone()).unwrap_or_else(|| "markdown".into());
            let fmts: Vec<&str> = if fmt == "all" {
                vec!["markdown", "json", "csv"]
            } else {
                vec![fmt.as_str()]
            };
            for f in fmts {
                println!("Served {}", plate::serve(&dish, &to, f, force)?.display());
            }
        }
        Cmd::Pack {
            recipe: r,
            out,
            dish,
            include,
        } => {
            let lr = recipe::resolve(&r, &books)?;
            let errs = recipe::validate(&lr);
            if !errs.is_empty() {
                bail!("refusing to pack an invalid recipe:\n  - {}", errs.join("\n  - "));
            }
            let dish_v = match dish {
                Some(sid) => {
                    let (s, _) = kitchen.load(&sid)?;
                    if s.recipe_id != lr.recipe.id {
                        bail!("session {} cooked {}, not {}", s.id, s.recipe_id, lr.recipe.id);
                    }
                    if s.status != "done" {
                        bail!("session {} is not finished", s.id);
                    }
                    let d = cook::dish(&lr, &s);
                    let md = plate::to_markdown(&d);
                    Some((d, md))
                }
                None => None,
            };
            let (m, h) = bundle::pack(
                &bundle::PackInput {
                    recipe: &lr,
                    dish: dish_v,
                    extra: include,
                },
                &out,
            )?;
            println!(
                "Packed {} ({} files, dish included: {})",
                out.display(),
                m.files.len(),
                m.includes_dish
            );
            println!("Manifest SHA-256: {h}");
            println!(
                "Tell the receiver this hash; they can check it with: recipe unpack {} --to <folder> --expect {h}",
                out.display()
            );
        }
        Cmd::Unpack {
            bundle: b,
            to,
            expect,
            force,
        } => {
            let rep = bundle::unpack(&b, &to, expect.as_deref(), force)?;
            println!(
                "Verified {} files against the manifest (SHA-256 {}).",
                rep.manifest.files.len(),
                rep.manifest_sha256
            );
            println!(
                "Recipe {} v{} \"{}\"; dish included: {}",
                rep.manifest.recipe_id, rep.manifest.recipe_version, rep.manifest.recipe_name, rep.manifest.includes_dish
            );
            println!("Unpacked to {}", to.display());
            if expect.is_none() {
                println!("Tip: ask the sender for the manifest hash and pass --expect to be sure it's the bundle they sent.");
            }
        }
        Cmd::Export { recipe: r, to, out, force } => {
            let lr = recipe::resolve(&r, &books)?;
            println!("Exported {}", export::export(&lr, &to, &out, force)?.display());
        }
        Cmd::Utensil { name, args } => {
            let mut map = BTreeMap::new();
            for kv in args {
                let (k, v) = kv.split_once('=').ok_or_else(|| anyhow!("--arg needs KEY=VALUE, got '{kv}'"))?;
                map.insert(k.trim().to_string(), v.to_string());
            }
            println!("{}", serde_json::to_string_pretty(&utensils::run(&name, &map)?)?);
        }
        Cmd::PolicyTable => {
            for row in recipebox::policy::table() {
                println!("{row}");
            }
        }
        Cmd::Ledger { op } => match op {
            LedgerOp::Verify { ledger: l, photos_root } => {
                let r = ledger::verify(&l, photos_root.as_deref())?;
                if r.ok {
                    println!("OK: {} entries, chain intact; {} photo(s) re-checked.", r.entries, r.photos_checked);
                } else {
                    println!("TAMPERED: {} problem(s) in {} entries:", r.problems.len(), r.entries);
                    for p in &r.problems {
                        println!("  - {p}");
                    }
                }
                if r.ok {
                    println!("Head: {}", r.head);
                } else {
                    println!("Last trusted head (before the first problem): {}", r.head);
                }
                println!("Note: {}", r.note);
                if !r.ok {
                    std::process::exit(1);
                }
            }
            LedgerOp::Show { ledger: l } => {
                for e in ledger::entries(&l)? {
                    println!("{}", serde_json::to_string_pretty(&e)?);
                }
            }
            LedgerOp::Csv { ledger: l } => print!("{}", plate::ledger_csv(&ledger::entries(&l)?)),
        },
    }
    Ok(())
}
