# Renaming the project

"Recipe Box" is a working name. On 2026-12-16 a name check found an established recipe app called
RecipeBox (with a ChatGPT/MCP integration) and a live US trademark, THE RECIPE BOX (Reg. 5080405,
class 9, recipe software). The project won't be published under that name.

Every spelling of the name derives from one display name, so a rename is one command:

~~~bash
python3 scripts/rename.py --name "New Name"            # dry run: lists every file and path it would change
python3 scripts/rename.py --name "New Name" --apply
cargo build && cargo test && pytest && python scripts/parity.py
python3 scrawl/check_scrawl.py --rust target/debug/recipe
~~~

| Spelling | Used for | Example after renaming to "Recipe Card" |
|---|---|---|
| `Recipe Box` | display name in docs, CLI help, headers | Recipe Card |
| `RecipeBox` | CamelCase mentions | RecipeCard |
| `recipe-box` | GitHub repo name | recipe-card |
| `recipebox` | crate, Python package, `.recipebox` bundles, `recipebox/1` and `recipebox-bundle/1` formats | recipecard |
| `RECIPEBOX` | environment variables (`RECIPEBOX_CLOCK`) | RECIPECARD |

The commands `recipe`, `recipe-py` and `recipe-scrawl` are generic and don't change.
Because nothing has been published, changing the format ids is safe now; after a public release it
would break old files, so pick the name before publishing.
