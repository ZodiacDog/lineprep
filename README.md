# Recipe Box

**Portable, shareable prompt recipes with vetted exact tools, for any AI.**

Created by **Michael L. McKnight (ML) / ML Innovations Research Lab** · Contributor: **Korg** (AI assistant)
Status: v0.1 prototype (Rust). License: MIT.

AI writes most code now, and AI runs on prompts. Recipe Box packages a piece of work as a **recipe**:

| | |
|---|---|
| **Ingredients** | typed inputs: photos, readings, notes, files |
| **Steps** | prompts (Markdown), run in order |
| **Utensils** | small, tested built-in tools for anything that must be exact: hashing, EXIF/GPS, unit conversion, a tamper-evident find ledger, geometry |
| **Plating** | the dish (output) served to a folder you choose as Markdown, JSON or CSV |
| **Share** | one `.recipebox` file with the recipe (and optionally the dish), checked by SHA-256 on arrival |

It works with **any AI**: paste prompts into any chat (manual mode), call any OpenAI-compatible API (OpenAI, xAI, Ollama, LM Studio), or export a recipe as an Agent Skills `SKILL.md`, a plain prompt file, or a Cursor rule.

The full design is in [DESIGN_BLUEPRINT.md](DESIGN_BLUEPRINT.md). The build history is in [BUILD_LOG.md](BUILD_LOG.md).

## Build

Needs Rust 1.85 or newer.

~~~bash
cargo build --release          # binary: target/release/recipe
cargo test                     # unit + end-to-end tests
./scripts/demo.sh              # offline demo with sample data (no AI called)
~~~

## Quick tour

~~~bash
recipe list                                   # recipes under ./cookbooks
recipe show boneyard.log-a-find
recipe validate --all
recipe utensils                               # the only code a recipe can run
~~~

### Cook a recipe offline (any AI, copy and paste)

~~~bash
recipe cook boneyard.log-a-find --ingredients samples/find-001.toml
#   -> runs the exact steps (EXIF, depth in metres, ledger append, verify)
#   -> writes kitchen/<session>/prompts/catalog.md and waits
# paste that file into any AI chat, save its reply, then:
recipe answer <session> --step catalog --file reply.md
recipe plate  <session> --to ~/Desktop/finds --format all     # serve the dish to the table
~~~

Ingredients can also be passed one at a time: `--set depth=65 --set depth_unit=ft`.

### Cook with an AI API

~~~bash
export RECIPE_AI_BASE_URL=https://api.x.ai/v1         # or https://api.openai.com/v1, http://localhost:11434/v1
export RECIPE_AI_MODEL=<model name>
export RECIPE_AI_API_KEY=<key>                         # not needed for local Ollama / LM Studio
recipe cook boneyard.site-monitoring --backend openai --set memory_readings=64000 --set faces="east face"
~~~

The key is read from the environment and is never written to the kitchen or the dish.

### Share

~~~bash
recipe pack boneyard.log-a-find --out find.recipebox --dish <session> --include boneyard-finds.jsonl
#   prints the manifest SHA-256: tell the receiver
recipe unpack find.recipebox --to received/ --expect <manifest sha256>
~~~

Unpacking checks every file's hash and size, refuses unlisted files, absolute paths, `..` and symlinks, and writes nothing unless everything checks out.

### Export for other AI systems

~~~bash
recipe export boneyard.soil-sampling --to skill  --out skills/            # Agent Skills folder with SKILL.md
recipe export boneyard.soil-sampling --to prompt --out soil.prompt.md     # paste into ChatGPT, Gemini, Grok, a custom GPT or a Gem
recipe export boneyard.soil-sampling --to cursor --out .cursor/rules/soil.mdc
~~~

### The find ledger

~~~bash
recipe ledger verify boneyard-finds.jsonl     # exit code 1 if anything was edited, removed or reordered
recipe ledger csv    boneyard-finds.jsonl
~~~

Each entry's SHA-256 covers its content and the previous entry's hash. Write down the **head** hash printed after each find somewhere the ledger's writer can't change (a text to the landowner, for example): that's what catches someone cutting off the newest entries or rewriting the whole file.

## The Boneyard Alaska cookbook

Five recipes for John Reeves's Ice Age fossil site near Fairbanks, where finds stay on his property and science travels as data: **log a find**, **photogrammetry capture plan**, **soil-layer sampling for Younger Dryas impact markers** (with an honest account of the controversy), **feather and soft-tissue search** (with sedimentary DNA as an option), and **autonomous site monitoring**. See [cookbooks/boneyard/README.md](cookbooks/boneyard/README.md). Sources are in the blueprint, §10.

## Writing a recipe

A recipe is a folder with `recipe.toml` (format `recipebox/1`) and Markdown prompt files in `steps/`. See the blueprint, §4, and any recipe under `cookbooks/boneyard/`. `recipe validate` catches unknown utensils, references to steps that haven't run yet, AI output fed into a utensil, and prompt paths outside the folder.

## Safety

- A recipe can't run arbitrary code. Utensils are a fixed built-in set; unknown names fail validation.
- AI output is stored and plated, never executed, and can't feed a utensil's arguments.
- Ingredient and step data is put into prompts inside labelled data fences, with forged fence markers neutralised. This reduces prompt injection but can't rule it out.

## Limitations (v0.1)

- The OpenAI-compatible client is tested against a local mock server; no live AI provider was called during development.
- There's no signing yet: bundle manifests and the ledger prove integrity, not authorship.
- Exports to SKILL.md, prompt or Cursor rule carry the instructions, but the receiving AI does the exact steps itself and may get them wrong.
- The sample photos and finds in `samples/` are synthetic.
- Python and SCRAWL ports and a GUI are on the roadmap (blueprint §12).
