# Project name

The final name is **LinePrep**, chosen by ML on 2026-12-16 at 4:20 PM CT. The earlier working name was
"Recipe Box", which was dropped after a name check found an established recipe app called RecipeBox
(with a ChatGPT/MCP integration) and a live US trademark, THE RECIPE BOX (Reg. 5080405, class 9,
recipe software).

If the project ever needs renaming again, every spelling of the name derives from one display name,
so it is one command. `scripts/rename.py` was written when the project was called "Recipe Box",
so its source spellings are the Recipe Box ones; edit them first if you rename again.

~~~bash
python3 scripts/rename.py --name "New Name"            # dry run: lists every file and path it would change
python3 scripts/rename.py --name "New Name" --apply
cargo build && cargo test && pytest && python scripts/parity.py
python3 scrawl/check_scrawl.py --rust target/debug/recipe
~~~

| Spelling | Used for | LinePrep |
|---|---|---|
| display name | docs, CLI help, headers | LinePrep |
| kebab slug | GitHub repo name | lineprep |
| compact slug | crate, Python package, `.lineprep` bundles, `lineprep/1` and `lineprep-bundle/1` formats | lineprep |
| upper slug | environment variables (`LINEPREP_CLOCK`) | LINEPREP |

The commands `recipe`, `recipe-py` and `recipe-scrawl` are generic and don't change.
