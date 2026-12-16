# LinePrep — Build Log

All times America/Chicago (CST, UTC-6).

## 2026-12-16 14:20 CST — Blueprint
- Wrote DESIGN_BLUEPRINT.md: vision, name options, landscape (Agent Skills, custom GPTs, Gems, Cursor rules, MCP), recipebox/1 format, architecture, utensils, find-ledger hash chain, share bundles, security, backends, Boneyard cookbook with sources, roadmap, limitations.
- Git author/committer: Michael L. McKnight <99559959+ZodiacDog@users.noreply.github.com>. Local commits only.

## 2026-12-16 14:16 CST — Name decided
- ML picked **Recipe Box** as the final name. Blueprint §2 records the decision; README and CLI help use it.

## 2026-12-16 14:20 CST — Core prototype compiles
- Rust crate recipebox (binary: recipe): format loader/validator, template data fencing, 8 utensils, SHA-256 find ledger, cook engine (manual + OpenAI-compatible), plating, bundles, exports. 34 unit tests pass; clippy -D warnings clean.
- Boneyard cookbook: 5 recipes with prompt bodies.

## 2026-12-16 14:30 CST — Prototype working end to end
- Added 5 end-to-end CLI tests (tests/cli.rs): whole cookbook validates; log-a-find offline with answer paste, plating in 3 formats, second find, ledger verify, tamper detection, refusal to append to a broken ledger; OpenAI-compatible backend against a local mock server (API key never stored); pack/unpack with hash pin and export to skill/prompt/cursor; bad input refused.
- Totals: 39 tests pass (34 unit + 5 end-to-end). cargo clippy --all-targets -D warnings clean. (rustfmt isn't installed on this box, so formatting wasn't machine-checked.)
- scripts/demo.sh + docs/DEMO_TRANSCRIPT.txt: offline demo with synthetic sample data; the AI answer in the demo is a hand-written sample, no AI was called.
- README, LICENSE (MIT), find-ledger head printed only for appends; broken ledgers report the last trusted head.
- No live AI provider was called. Nothing pushed; local commits only.

## 2026-12-16 14:40 CST — v1 name check: serious conflict, publishing held
- GitHub ZodiacDog/recipe-box free; PyPI recipe-box and npm recipe-box taken; crates.io free.
- RecipeBox (recipebox.com, eMeals) is an established recipe app with a live MCP server / ChatGPT app; USPTO THE RECIPE BOX Reg. 5080405 (class 9 recipe software) is LIVE. Under the brief's stop rule this is a serious conflict: nothing was published. Replacement names are being vetted (Recipe Card first).

## 2026-12-16 15:05 CST — Python and SCRAWL editions, three-way parity
- python/recipebox: full Python port (same CLI, format, 8 utensils, ledger, bundles, exports, manual and OpenAI-compatible backends), standard library only (+ tomli on 3.10). 41 pytest tests pass on Python 3.10 and 3.13.
- python/recipebox_scrawl + 5 SCRAWL programs (step_action, ref_check, ledger_entry, bundle_entry, unpack_gate): every engine decision runs on rosetta 1.4.0; the Python host does text, files, ZIP, HTTP and EXIF.
- scrawl/check_scrawl.py: all 5 programs check clean, frames round-trip byte-identical; 800 domain cases + 400 out-of-range cases agree across SCRAWL, Python and Rust (0 mismatches).
- scripts/parity.py: a 69-command script through all three editions with a fixed clock; stdout, stderr, exit codes, 61 output files, 8 bundle manifests, AI requests to a mock server, and cross-edition unpacking are identical.

## 2026-12-16 15:20 CST — Release polish (local only)
- Broad-audience README with 2-minute quickstarts per edition and a call for volunteers; CONTRIBUTING, CHANGELOG 1.0.0, feedback and bug issue forms, GitHub Actions CI (Python 3.10-3.13, Rust fmt/clippy/test, SCRAWL check + parity).
- scripts/rename.py + docs/RENAMING.md: one-step rename. Tested on a copy renamed to "Recipe Card": Rust 41 tests, pytest 41, parity OK, SCRAWL check OK, no old spellings left.
- Rust: cargo fmt --check, clippy -D warnings and 41 tests clean. Nothing pushed; no repo created.


## 2026-12-16 16:21 (local time) - Renamed to LinePrep
- scripts/rename.py: Recipe Box -> LinePrep, RecipeBox -> LinePrep, recipe-box -> lineprep, RECIPEBOX -> LINEPREP, recipebox -> lineprep; 58 files edited, 2 paths moved.

## 2026-12-16 16:20 CST — Final name: LinePrep
- ML picked **LinePrep** and said to make the repo. The rename above changed the display name, crate, Python packages (python/lineprep, python/lineprep_scrawl), .lineprep bundles, lineprep/1 and lineprep-bundle/1 formats, and LINEPREP_CLOCK. Recipe vocabulary unchanged.
- Blueprint §2 corrected: the rename script had also rewritten the name of the conflicting product (RecipeBox) in the history note.
- Rechecked: cargo fmt --check, clippy -D warnings, 41 Rust tests; ruff; 41 pytest on Python 3.10 and 3.13; SCRAWL check (800 + 400 cases, 0 mismatches); three-edition parity (69 commands, identical). Demo transcript regenerated.
