# Recipe Box

**Save the way you work with AI as a recipe. Share it. Get the same good result every time, with any AI.**

> **Working name.** "Recipe Box" is the project's working name while a final name is chosen
> (a name check found an existing recipe app and trademark called Recipe Box). The code is set up
> so the name can be changed in one step; see [docs/RENAMING.md](docs/RENAMING.md).

Created by **Michael L. McKnight (ML) / ML Innovations Research Lab** · Contributor: **Korg** (AI assistant) · MIT License · v1.0.0

---

## What is it, in plain words?

You know how a good recipe card lets anyone make your grandmother's pie? Recipe Box does that for
work you do with AI.

A **recipe** is a small folder that says:

- **Ingredients**: what you give it (a photo, a measurement, some notes),
- **Steps**: what to ask the AI, in order,
- **Utensils**: small built-in tools for the parts that must be exactly right (GPS from a photo,
  feet to metres, a fingerprint of a file), so the AI never has to guess at arithmetic,
- **Plating**: how the finished result (the **dish**) is served: a tidy Markdown page, JSON or a spreadsheet file.

You can **share** a recipe (and even a finished dish) as one `.recipebox` file. When someone opens it,
Recipe Box checks that nothing inside was changed on the way.

It works with **any AI**: paste the prompt into ChatGPT, Grok, Gemini, Claude or any chat and paste the
reply back; or connect any OpenAI-compatible service (OpenAI, xAI, a local Ollama or LM Studio); or
export a recipe as an Agent Skill (`SKILL.md`), a plain prompt file, or a Cursor rule.

### Who is it for?

Anyone who repeats a task with AI and wants it done the same careful way each time: a field
researcher logging finds, a teacher building lesson plans, a small business writing product
listings, a hobbyist cataloguing a collection. The first cookbook in this repo is for a real Ice Age
fossil site in Alaska (see below), and it's a good example of the idea.

---

## Try it in 2 minutes

Pick one edition. All three behave the same way: same commands, same recipe files, same results,
down to the byte (this is tested; see [Three editions, one result](#three-editions-one-result)).

First, get the code:

~~~bash
git clone https://github.com/ZodiacDog/<repo-name>.git
cd <repo-name>
~~~

### Python (easiest)

Needs Python 3.10 or newer.

~~~bash
python -m pip install -e .
recipe-py validate --all
recipe-py cook boneyard.log-a-find --ingredients samples/find-001.toml
~~~

### Rust (fastest, single binary)

Needs Rust 1.85 or newer ([rustup.rs](https://rustup.rs)).

~~~bash
cargo build --release
./target/release/recipe validate --all
./target/release/recipe cook boneyard.log-a-find --ingredients samples/find-001.toml
~~~

### SCRAWL (every decision runs on the SCRAWL VM)

Needs Python 3.10+ and Rust (to install the SCRAWL `rosetta` 1.4.0 virtual machine).

~~~bash
cargo install --locked --git https://github.com/ZodiacDog/SCRAWL-v1.1 --tag v1.4.0 --bin rosetta
python -m pip install -e .
recipe-scrawl validate --all
recipe-scrawl cook boneyard.log-a-find --ingredients samples/find-001.toml
~~~

### What just happened

The `cook` command read a (synthetic, example) photo's GPS position, converted the depth to metres,
added the find to a tamper-evident log, checked the log, and then stopped at the one step that needs
an AI. It printed something like:

~~~text
Waiting for an AI answer on step 'catalog' (session 20261216-...).
1. Open kitchen/20261216-.../prompts/catalog.md and paste it into any AI chat.
2. Save the AI's reply to a file, then run:
   recipe answer 20261216-... --step catalog --file <reply.md>
~~~

Do that (or use the example answer in `samples/answers/find-001-catalog.md`), then serve the dish:

~~~bash
recipe-py answer <session> --step catalog --file samples/answers/find-001-catalog.md
recipe-py plate  <session> --to my-dish --format all
~~~

(Use `recipe` or `recipe-scrawl` instead of `recipe-py` for the other editions.) Open
`my-dish/`: you'll find the result as Markdown, JSON and CSV.

---

## We're looking for volunteers

This is v1.0.0 and it needs real people to try it. If you have 10 minutes:

1. Clone it and run the 2-minute quickstart above with any edition.
2. Try one of the Boneyard recipes with your favourite AI, or write a tiny recipe of your own
   (copy any folder under `cookbooks/boneyard/` and edit it).
3. Tell us how it went: open a **Feedback** issue (there's a short form), even if it's one line.
   "I got stuck at step 2" is gold.

Especially welcome: people who aren't programmers, Windows and macOS testers, and anyone with a
repetitive AI task they'd like to turn into a recipe. See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## The Boneyard Alaska cookbook (the first real use)

Five recipes for John Reeves's Ice Age fossil site near Fairbanks, where finds stay on the property
and the science travels as data:

| Recipe | What it does |
|---|---|
| **Log a find** | photo GPS + depth + notes into a tamper-evident find log, then an AI writes the catalogue entry |
| **Photogrammetry plan** | exact camera spacing and shot counts for a 3D model of a find |
| **Soil-layer sampling** | sample depths and labels for a section, with an honest note on the Younger Dryas impact debate |
| **Feather and soft-tissue search** | a careful screening protocol (sedimentary DNA as an option) |
| **Site monitoring** | how long a data logger's memory lasts, plus a monitoring plan |

The sample photos, finds and answers in `samples/` are **example data**: synthetic, made for the demo.
See [cookbooks/boneyard/README.md](cookbooks/boneyard/README.md); sources are in the blueprint, §10.

---

## More things you can do

~~~bash
recipe list                                    # recipes under ./cookbooks
recipe show boneyard.log-a-find                # ingredients and steps
recipe utensils                                # the only code a recipe can run
recipe utensil units.length --arg value=65 --arg from=ft --arg to=m
~~~

### Cook with an AI service instead of copy and paste

~~~bash
export RECIPE_AI_BASE_URL=https://api.x.ai/v1         # or https://api.openai.com/v1, http://localhost:11434/v1
export RECIPE_AI_MODEL=<model name>
export RECIPE_AI_API_KEY=<key>                         # not needed for local Ollama / LM Studio
recipe cook boneyard.site-monitoring --backend openai --ingredients samples/site-monitoring.toml
~~~

The key is read from the environment and is never written to the kitchen or the dish.

### Share a recipe (and a dish)

~~~bash
recipe pack boneyard.log-a-find --out find.recipebox --dish <session> --include demo-out/boneyard-finds.jsonl
#   prints the manifest SHA-256: send it to the receiver separately
recipe unpack find.recipebox --to received/ --expect <manifest sha256>
~~~

Unpacking checks every file's fingerprint (SHA-256) and size, refuses unlisted files, absolute paths,
`..` and symlinks, and writes nothing unless everything checks out. A bundle packed by one edition
unpacks in the others with the same hash.

### Export for other AI systems

~~~bash
recipe export boneyard.soil-sampling --to skill  --out skills/            # Agent Skills folder with SKILL.md
recipe export boneyard.soil-sampling --to prompt --out soil.prompt.md     # paste into ChatGPT, Gemini, Grok, a custom GPT or a Gem
recipe export boneyard.soil-sampling --to cursor --out .cursor/rules/soil.mdc
~~~

### The find log (ledger)

~~~bash
recipe ledger verify demo-out/boneyard-finds.jsonl     # exit code 1 if anything was edited, removed or reordered
recipe ledger csv    demo-out/boneyard-finds.jsonl
~~~

Each entry's SHA-256 covers its content and the previous entry's hash. Write down the **head** hash
printed after each find somewhere the log's writer can't change (a text to the landowner, for
example): that's what catches someone cutting off the newest entries or rewriting the whole file.

---

## Writing a recipe

A recipe is a folder with `recipe.toml` (format `recipebox/1`) and Markdown prompt files in
`steps/`. Start by copying a folder under `cookbooks/boneyard/`. `recipe validate` catches unknown
utensils, references to steps that haven't run yet, AI output fed into a utensil, and prompt paths
outside the folder. The full format is in [DESIGN_BLUEPRINT.md](DESIGN_BLUEPRINT.md), §4.

---

## Three editions, one result

| Edition | Folder | Command | What runs where |
|---|---|---|---|
| Rust | `src/` | `recipe` | everything in Rust |
| Python | `python/recipebox/` | `recipe-py` | everything in Python (standard library only, plus `tomli` on 3.10) |
| SCRAWL | `python/recipebox_scrawl/` | `recipe-scrawl` | every decision on the SCRAWL VM; the Python host does text, files, ZIP, HTTP and EXIF |

The engine's decisions (what to do with each step, whether a `{{reference}}` is allowed, what's
wrong with a log line, whether a bundle entry or a whole bundle may be unpacked) are five small
policies written three times: `src/policy.rs`, `python/recipebox/policy.py` and five SCRAWL programs
in `python/recipebox_scrawl/programs/`.

How it's checked (and run in CI):

- `python scripts/parity.py` runs the same 69-command script (cooking all five recipes, plating,
  logging, tampering, packing, unpacking tampered bundles, exports, utensils, the AI-service backend
  against a local mock server) through all three editions with a fixed clock, and compares every
  output, exit code, file, log, bundle manifest and AI request byte for byte. Bundles are also
  unpacked across editions.
- `python scrawl/check_scrawl.py --rust target/release/recipe` compiles each SCRAWL program,
  round-trips its frame, checks its documented sample, and compares all 800 policy cases (plus 400
  out-of-range cases) across SCRAWL, Python and Rust.

---

## Safety

- A recipe can't run arbitrary code. Utensils are a fixed built-in set; unknown names fail validation.
- AI output is stored and plated, never executed, and can't feed a utensil's arguments.
- Ingredient and step data goes into prompts inside labelled data fences, with forged fence markers
  neutralised. This reduces prompt injection but can't rule it out.

## Honest limitations (v1.0.0)

- The AI-service client is tested against a local mock server; no live AI provider was called during development.
- There's no signing yet: bundle manifests and the log prove integrity (nothing changed), not authorship (who made it).
- Exports to SKILL.md, prompt or Cursor rule carry the instructions, but the receiving AI does the exact steps itself and may get them wrong.
- The Python EXIF reader handles JPEG, TIFF, PNG and WebP; HEIC/HEIF photos aren't supported yet (convert to JPEG first).
- In the SCRAWL edition, SCRAWL makes the decisions; text handling, hashing, ZIP, HTTP and EXIF are done by the Python host, because SCRAWL is a small register machine with no strings or I/O.
- There's no graphical app yet; it's a command-line tool.
- Example data in `samples/` is synthetic.

## Development

~~~bash
cargo test && cargo clippy --all-targets -- -D warnings && cargo fmt --check   # Rust
python -m pip install -e ".[dev]" && pytest && ruff check .                   # Python
python scrawl/check_scrawl.py --rust target/debug/recipe                      # SCRAWL (needs rosetta)
python scripts/parity.py                                                      # all three editions
./scripts/demo.sh                                                             # offline demo transcript
~~~

Design: [DESIGN_BLUEPRINT.md](DESIGN_BLUEPRINT.md) · History: [BUILD_LOG.md](BUILD_LOG.md) · Changes: [CHANGELOG.md](CHANGELOG.md)

## Credits

Created by **Michael L. McKnight (ML)**, ML Innovations Research Lab (GitHub: [@ZodiacDog](https://github.com/ZodiacDog)).
Contributor: **Korg**, an AI assistant. SCRAWL is ML's AI language ([SCRAWL-v1.1](https://github.com/ZodiacDog/SCRAWL-v1.1)).
The Boneyard Alaska cookbook was written for John Reeves's site; it gives guidance, not permission:
follow the landowner's rules and local law.

MIT License: see [LICENSE](LICENSE).
