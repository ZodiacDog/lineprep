# Contributing to Recipe Box

Thanks for helping. You don't need to be a programmer to contribute.

## The most useful things right now

1. **Try it and tell us.** Run the 2-minute quickstart in the README with any edition and open a
   **Feedback** issue. Short is fine. Say what you tried, what you expected and what happened.
2. **Share a recipe idea.** Describe a task you repeat with AI. We'll help turn it into a recipe.
3. **Write a recipe.** Copy a folder under `cookbooks/boneyard/`, change it, run
   `recipe validate <folder>`, and open a pull request that adds a new cookbook folder.
4. **Code.** Fixes and features are welcome. Please read the rules below first.

## Rules for code changes

- **Three editions, one behaviour.** Rust (`src/`), Python (`python/recipebox/`) and SCRAWL
  (`python/recipebox_scrawl/`) must stay byte-for-byte identical in output. If you change behaviour,
  change all three (the SCRAWL programs only if a decision policy changes), then run
  `python scripts/parity.py`. CI runs it too.
- **Utensils are vetted code.** A new utensil needs tests in Rust and Python, an entry in both catalogs,
  and a short note on why the AI can't be trusted to do it.
- **No AI output is ever executed**, and AI output can't feed a utensil's arguments. Keep it that way.
- **Example data is labelled as example data.** Never commit real personal data or real site coordinates.
- Rust: `cargo fmt` and `cargo clippy --all-targets -- -D warnings` must be clean.
  Python: `ruff check .` and `ruff format --check .` must be clean, and `pytest` must pass.

## Local setup

~~~bash
cargo build && cargo test
python -m pip install -e ".[dev]" && pytest
cargo install --locked --git https://github.com/ZodiacDog/SCRAWL-v1.1 --tag v1.4.0 --bin rosetta
python scrawl/check_scrawl.py --rust target/debug/recipe
python scripts/parity.py
~~~

## Conduct

Be kind, assume good faith, and keep feedback about the work. Maintainers may remove comments that aren't.

By contributing you agree your contribution is released under the MIT License (see LICENSE).
