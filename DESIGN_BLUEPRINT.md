# LinePrep — Design Blueprint

**Status:** v1.0.0 (Rust, Python and SCRAWL editions), 2026-12-16 (America/Chicago)
**Creator:** Michael L. McKnight (ML) / ML Innovations Research Lab
**Contributor:** Korg (AI assistant)
**Name:** LinePrep (final, chosen by ML on 2026-12-16 at 4:20 PM CT; formerly the working name Recipe Box; see §2)
**Languages:** Rust, Python and SCRAWL (rosetta 1.4.0)

---

## 1. Vision

AI now writes most code, and AI runs on prompts. So the reusable unit of work is shifting from "a program" to "a set of instructions plus a few exact tools". LinePrep packages that unit as a **recipe**:

| Kitchen word | What it is in LinePrep |
|---|---|
| **Ingredients** | The inputs: photos, readings, notes, numbers, files. Declared and typed up front. |
| **Steps** | The prompts, written in Markdown, run in order. |
| **Utensils** | Small, real, tested pieces of code for anything that must be exact: hashing, unit conversion, EXIF/GPS reading, a tamper-evident log, geometry. The AI never "does math in its head" when a utensil can do it. This is what keeps a recipe from being fantasy junk code. |
| **Plating** | The output format (Markdown, JSON, CSV) and where it goes. "Serving to the table" = saving the dish to a folder you choose, as easily as clicking Save. |
| **The dish** | The data a cooked recipe produces. |
| **Share** | One portable file holding the recipe and, if you want, the dish, with a SHA-256 manifest checked on arrival. |

A recipe can be a **shortcut** (one prompt, one answer), a **procedure** (a field protocol with checkpoints), or a **program** (several steps feeding each other, with utensils doing the exact parts).

Design goals, in priority order:

1. **Real and functional.** Every utensil is tested code. Nothing claims to have run an AI that did not run.
2. **AI-system agnostic.** A recipe works with any chat AI by copy and paste (manual mode), with any OpenAI-compatible API (OpenAI, xAI, local Ollama / LM Studio), and exports to the formats other systems already read (SKILL.md, plain prompt, Cursor rule).
3. **Safe by construction.** A recipe cannot run arbitrary code. Utensils are a fixed, vetted, built-in set.
4. **Human-readable.** A recipe is a folder of TOML and Markdown you can read and edit in Notepad.
5. **Shareable and verifiable.** Bundles carry hashes; tampering is detected on unpack.

## 2. Name — decided: **LinePrep**

**Working name:** Recipe Box (2026-12-16, earlier the same day).

**Decision (2026-12-16, 4:20 PM CT):** ML chose **LinePrep** as the final name. It is used everywhere: README, CLI help, crate description, and this blueprint. The command-line binary is `recipe` and the Rust crate is `lineprep`.

Options that were considered, for the record:

| Name | Why it was considered | Note |
|---|---|---|
| Recipe Box (first choice) | Plain, warm, says exactly what it is | Dropped: an established RecipeBox app and a live THE RECIPE BOX trademark (see the update below) |
| **LinePrep** (chosen) | Kitchen "line prep": getting everything ready before service, which fits preparing recipes for AI | Vetted 2026-12-16: no trademark hits; packages and ZodiacDog slug free |
| Prompt Pantry | Alliterative; the pantry holds ingredients and recipes | |
| Plated | Output-first: your work, served | Common word, may collide with food brands |
| Sous (as in sous-chef) | The AI is your sous-chef | Short names are often taken on package registries |
| Mise (mise en place) | "Everything in its place" | Collides with the popular `mise` developer tool |



> **Update 2026-12-16 (v1 release check): name on hold.** Before publishing, a name check found an
> established product called RecipeBox (RecipeBox LLC / eMeals: recipebox.com, App Store 4.7 stars with
> 14K ratings, plus a live RecipeBox MCP server / ChatGPT app) and a live USPTO registration, THE RECIPE BOX
> (serial 86733482, Reg. 5080405, class 9, recipe-management software). PyPI and npm "recipe-box" are also
> taken. Publishing was held until ML picked a replacement.
>
> **Update 2026-12-16, 4:20 PM CT: final name LinePrep.** After vetting several candidates, ML picked
> **LinePrep**. The vetting found no USPTO hits for LINEPREP or LINE PREP, the ZodiacDog/lineprep slug and
> the lineprep package names free, lineprep.dev/.io/.ai/.app unregistered, and no restaurant, kitchen or AI
> product with the name. lineprep.com is registered (parked), and Tracelyx has an image-preparation tool
> called LinePrep. The recipe vocabulary (recipes, utensils, cookbooks, plating) stays as it is.

## 3. Landscape: what already exists, and how LinePrep differs

| System | What it is | Portable file? | Runs code? | How LinePrep interoperates |
|---|---|---|---|---|
| **Agent Skills / SKILL.md** (Anthropic, Oct 2025; open spec at agentskills.io) | A folder with `SKILL.md` (YAML frontmatter `name` ≤64 chars lowercase-hyphen, `description` ≤1024 chars) plus optional `scripts/`, `references/`, `assets/` | Yes (folder) | Yes: bundled scripts are executed by the agent | `recipe export --to skill` writes a spec-conformant skill folder. Utensil steps become exact instructions; no scripts are bundled, so nothing executes. |
| **Custom GPTs** (OpenAI, Nov 2023) | Instructions + knowledge files + "actions" (OpenAPI calls) inside ChatGPT | No; lives in ChatGPT, shared by link/store | Via actions and Code Interpreter | `recipe export --to prompt` produces text to paste as a GPT's instructions. |
| **Gemini Gems** (Google, 2024) | Custom instructions (+ files) inside Gemini | No; lives in Google's apps | No (beyond Gemini's own tools) | Same plain-prompt export pasted into a Gem. |
| **Cursor rules** (`.cursor/rules/*.mdc`) | Markdown with `description`, `globs`, `alwaysApply` frontmatter that steers a coding agent in a repo | Yes, but project-scoped and code-focused | No (the agent may run tools) | `recipe export --to cursor` writes an `.mdc` rule. |
| **MCP** (Model Context Protocol, Anthropic, Nov 2024) | A protocol: servers expose tools, resources and **prompts** to AI clients | It is a wire protocol, not a file | Server code runs | Roadmap: `recipe serve --mcp` exposes recipes as MCP prompts and utensils as MCP tools. |
| **AGENTS.md** and similar | Repo-level plain-Markdown guidance for coding agents | Yes | No | Plain-prompt export works here too. |

**What LinePrep adds that none of these combine:**

- **Typed ingredients** declared up front, so a recipe can check its inputs before an AI sees them.
- **Utensils with exact, tested results,** with a fixed vetted set instead of arbitrary scripts.
- **A dish with provenance:** the output records recipe id + version, backend, ingredient file hashes, and every step's output.
- **Share bundles** with a SHA-256 manifest verified on unpack.
- **Manual mode** that works with any AI on earth, including ones with no API, by copy and paste.

Honest framing: Agent Skills is the closest relative, and its momentum is real. LinePrep should **export to it**, not fight it.

## 4. Recipe file format — `lineprep/1`

A recipe is a folder:

```
log-a-find/
├── recipe.toml          # manifest (required)
└── steps/
    ├── 10-context.md    # prompt bodies, Markdown
    └── 30-summary.md
```

A **cookbook** is a folder of recipes plus `cookbook.toml` (title, summary, authors, license).

### 4.1 `recipe.toml`

```toml
format  = "lineprep/1"          # format version; readers reject unknown majors
id      = "boneyard.log-a-find"  # dotted, lowercase: cookbook.recipe
name    = "Log a find"
version = "0.1.0"                # the recipe's own semver
kind    = "procedure"            # shortcut | procedure | program
summary = "One line: what it does and when to use it."
authors = ["ML / ML Innovations Research Lab", "Korg (AI assistant)"]
license = "MIT"
tags    = ["paleontology", "field"]
system  = "Optional system preamble for prompt steps."

[[ingredients]]
id = "photo"          # [a-z0-9_]+
kind = "file"         # text | number | file | choice
label = "Photo of the find, in place"
required = true
# optional: unit = "m", default = "...", choices = ["a","b"], help = "..."

[[steps]]
id = "exif"
kind = "utensil"      # utensil | prompt
utensil = "exif.read" # must be in the built-in set (§6)
with = { path = "{{ingredients.photo}}" }

[[steps]]
id = "summary"
kind = "prompt"
prompt = "steps/30-summary.md"

[plating]
title = "Find record"
formats = ["markdown", "json", "csv"]
default = "markdown"
```

### 4.2 Templates

Prompt bodies and utensil arguments use `{{ingredients.X}}`, `{{steps.Y}}` and `{{steps.Y.field}}`. Rules:

- In **prompt bodies**, every substituted value is wrapped in a fenced **data block** that labels it as untrusted data, not instructions (§8).
- In **utensil arguments**, substitution is plain text, but a utensil argument may reference only **ingredients and earlier utensil steps**, never prompt-step output. AI text can never choose a file path, a ledger, or a number fed to a utensil. `validate` enforces this.
- Unknown references are validation errors, not silent blanks.

### 4.3 Versioning

`format = "lineprep/1"`: readers accept `lineprep/1` and refuse anything else with a clear message. Additive fields keep `/1`; breaking changes bump to `/2` with a migration note. Each recipe also carries its own `version`, recorded in every dish.

## 5. Architecture

```
         ┌──────────── recipe CLI (Rust) ─────────────┐
recipe ─►│ loader+validator ─► cook engine ─► plating │─► dish.md / .json / .csv
folder   │        │               │   │               │
         │   template renderer    │   └─ utensils (fixed built-in set)
         │   (data fencing)       │
         │                 AI backend trait            │
         │        ┌──────────────┴───────────┐         │
         │     manual (copy/paste)    OpenAI-compatible HTTP
         │                                   (OpenAI, xAI, Ollama, LM Studio)
         │  pack/unpack (zip + SHA-256 manifest) · export (skill/prompt/cursor)
         └────────────────────────────────────────────┘
```

**Cooking sessions ("the kitchen").** `recipe cook` creates `kitchen/<session>/state.json`. Steps run in order; each step's output is stored in state. When a prompt step meets the **manual** backend, the engine writes `prompts/<step>.md`, stops, and tells the user how to paste the answer back (`recipe answer`, then `recipe resume`). With the HTTP backend it calls the API and continues. A finished session holds the dish, which `recipe plate` serves to any folder.

**The dish** (`dish.json`) records: recipe id, name, version, session id, cooked-at time, backend (and model), ingredient values (files as path + SHA-256 + size, not contents), and each step's output.

## 6. Utensils (built-in, vetted, tested)

| Utensil | Does | Used by |
|---|---|---|
| `hash.sha256` | SHA-256 of a file | all |
| `exif.read` | Camera, timestamp, GPS lat/lon/alt (decimal degrees) from a photo's EXIF | log-a-find, photogrammetry |
| `findlog.append` | Appends a find to a hash-chained JSON Lines ledger | log-a-find, feather-search |
| `findlog.verify` | Re-checks every link; reports edits, deletions, reordering, broken photo hashes | log-a-find |
| `units.length` | Exact length conversion (mm, cm, m, km, in, ft, yd) | depth/layer fields |
| `photogrammetry.plan` | Field of view, ground sample distance and photos per ring for a target overlap | photogrammetry |
| `sampling.intervals` | Contiguous sample-interval table (ids, top/bottom depths) for a section | soil sampling |
| `logger.capacity` | How many days a data logger lasts at a given interval and memory size | site monitoring |

### 6.1 The find ledger (tamper-evident hash chain)

Borrowed from KEYSTONE13's idea (ML's tamper-evident log), simplified to plain SHA-256 so anyone can verify without a key:

- File: JSON Lines, one entry per line.
- Entry: `{ "seq", "recorded_at", "prev", "payload", "hash" }`, where `prev` is the previous entry's `hash` (64 zeros for the first), and `hash = SHA-256(canonical JSON of {seq, recorded_at, prev, payload})`. Canonical JSON = keys sorted, no whitespace, UTF-8.
- `payload` holds the find: find id, description, depth + unit, layer, GPS (from EXIF or typed), photo path + SHA-256, finder, notes.
- **Detected:** any edited field, a deleted or inserted entry, reordering, a photo file changed after logging.
- **Not detected from the file alone:** someone deleting the *last* entries, or rewriting the whole chain from scratch (there is no secret key). Fix: write down or publish the **head hash** (printed after every append) somewhere the writer can't change: a text to the landowner, an email, a printed log sheet. That's the same "outside anchor" lesson KEYSTONE13 documents. KEYSTONE13's HMAC chain is the upgrade path when a keyed chain is wanted.

## 7. Share bundles — `lineprep-bundle/1`

- One `.lineprep` file = a standard ZIP (any OS can open it).
- `MANIFEST.json` at the root: format, created-at, recipe id + version, `includes_dish`, and `files: [{path, sha256, bytes}]`.
- Contents: `recipe/…` (the recipe folder), and optionally `dish/…` (the plated dish plus any ledger).
- **Unpack verifies** every file's hash and size, refuses files not listed in the manifest, refuses absolute paths, `..` and symlinks (zip-slip), and refuses to overwrite unless `--force`. The manifest's own SHA-256 is printed so a sender can read it to the receiver; `--expect <hash>` pins it.
- Honest limit: a hash manifest proves the bundle wasn't altered *after* it was packed, not *who* packed it. Signing (Ed25519 / minisign) is on the roadmap.

## 8. Security model

1. **No arbitrary code, ever.** There is no "run a script" utensil. Unknown utensil names fail validation. Future third-party utensils (roadmap) must be pinned by hash and approved explicitly by the user per utensil, and run sandboxed (WASM with no file or network access except what's granted).
2. **AI output is data.** It is stored and plated, never executed, and it cannot pick which steps run (the recipe fixes the order) or feed utensil arguments (§4.2).
3. **Prompt injection.** Ingredient text, file-derived data, and earlier answers are inserted inside labeled data fences (`<<<DATA … >>>` / `<<<END DATA … >>>`) with a standing instruction that fenced content is information, not commands. This **reduces** but does not eliminate injection risk; models can still be fooled. Because AI output has no power to act, the worst case is a wrong or misleading text answer, which the dish records alongside its inputs.
4. **Files.** File ingredients are read only, hashed, and never uploaded except as text the recipe explicitly puts into a prompt. (The prototype sends no file contents to any AI; EXIF values are extracted locally.)
5. **Network.** Only the HTTP backend talks to the network, only to the configured endpoint, and only when chosen. API keys come from environment variables and are never written to the dish or the kitchen.
6. **Bundles.** See §7. Unpacking never executes anything.

## 9. AI backends

| Backend | How | Config |
|---|---|---|
| `manual` (default) | Writes each assembled prompt to a file; you paste it into any AI and paste the answer back | none |
| `openai` | POST `{base}/chat/completions` (the OpenAI Chat Completions shape), which OpenAI, xAI, Ollama and LM Studio all serve | `RECIPE_AI_BASE_URL` (e.g. `https://api.openai.com/v1`, `https://api.x.ai/v1`, `http://localhost:11434/v1`), `RECIPE_AI_MODEL`, `RECIPE_AI_API_KEY` (optional for local) |

Later: native Anthropic and Gemini APIs, and MCP.

## 10. The Boneyard Alaska cookbook

**Context.** The Boneyard Alaska is John Reeves's 5-acre patented mining claim in Fairbanks. Since its discovery in 2007 the family has recovered an estimated 250,000+ Pleistocene fragments from frozen "muck", mostly exposed with a hydraulic water cannon rather than heavy equipment ([theboneyardak.com/about](https://www.theboneyardak.com/about)). Reeves has described his most significant find as a blue feather from inside the hollow end of a 10-foot mammoth tusk under deep overburden (Joe Rogan Experience #1918, Dec 30 2022). As far as we know the feather has **not** been formally identified or dated in a published study, so the cookbook treats it as a lead to investigate, not a result.

**House rules baked into every recipe:**
- Everything stays on the landowner's property. Science travels as data: photos, 3D models, logs, measurements. Lab samples leave only with the landowner's written permission and are recorded in the ledger.
- Non-destructive first. Photograph and measure before anything is moved.
- If anything that could be human remains or a cultural artifact turns up: stop, leave it in place, and notify the appropriate authorities.
- Drone flights follow FAA Part 107; Fairbanks has controlled airspace around its airport and military bases, so check authorization (e.g. LAANC) before every flight.

### 10.1 Log a find (`boneyard.log-a-find`, procedure)
Ingredients: photo, find id, description, depth + unit, layer/context, finder, notes, ledger path. Steps: hash the photo → read EXIF/GPS → normalize depth to metres → append to the hash-chain ledger → verify the ledger → AI step drafts a one-paragraph field-catalog entry and a checklist of anything missing (scale bar in photo? orientation? context photo?). Why it matters: finds that stay on private land are only scientifically useful if their records are trustworthy; a verifiable chain plus an outside head-hash anchor gives that.

### 10.2 Photogrammetry capture plan (`boneyard.photogrammetry-plan`, procedure)
Computes field of view, ground sample distance and photos per ring from the camera and object size, then the AI writes a capture checklist. Protocol basis: Mallison & Wings (2014) *Photogrammetry in paleontology – a practical guide*, Journal of Paleontological Techniques 12:1–31; Historic England (2017) *Photogrammetric Applications for Cultural Heritage*. Key practice: fixed focal length and manual exposure; low ISO; enough depth of field (≈f/8–f/11); soft, even light; high overlap between neighbouring photos (commonly 60–80%); several rings at different heights plus top views; at least two calibrated scale bars and a colour chart in frame; move the camera, not the bone. Open-source processing: Meshroom (AliceVision) or COLMAP; commercial: Agisoft Metashape, RealityCapture.

### 10.3 Soil-layer sampling for Younger Dryas impact markers (`boneyard.soil-sampling`, procedure)
Builds a contiguous sample-interval table and a lab-ready sampling plan. **Honest framing first:** the Younger Dryas Impact Hypothesis (YDIH) proposes a cosmic impact or airburst at ≈12,800 years ago. Proponents report magnetic and melt spherules, a platinum anomaly, nanodiamonds, melt glass and other markers (Firestone et al. 2007, PNAS 104:16016; Kennett et al. 2009, Science 323:94; Bunch et al. 2012, PNAS 109:E1903; Petaev et al. 2013, PNAS 110:12917; Moore et al. 2017, Sci. Rep. 7:44031). Others failed to reproduce key results or reject the hypothesis (Surovell et al. 2009, PNAS 106:18155; Daulton et al. 2010, PNAS 107:16043; Pinter et al. 2011, Earth-Sci. Rev. 106:247; Holliday et al. 2023, "Comprehensive refutation of the YDIH", Earth-Sci. Rev. 247:104502). It is contested, and the majority view is skeptical. Shocked quartz with planar deformation features is regarded as diagnostic of impact *if* properly documented (French & Koeberl 2010, Earth-Sci. Rev. 98:123). **Site caveat:** interior Alaska "muck" is largely retransported silt and organics, often reworked downslope and by thaw (Péwé 1975, USGS Prof. Paper 835), and this site has also been disturbed by historic dredging/hydraulic work. A meaningful test therefore needs an *undisturbed*, *independently dated* section (radiocarbon on plant macrofossils bracketing ≈12.8 ka) and replication by an independent lab. Sampling practice: clean the face, sample contiguously in small intervals, log each bag in the ledger, avoid metal tools for samples meant for platinum work, keep a blank. Markers need lab methods: magnetic separation + SEM/EDS (spherules), ICP-MS (Pt), TEM (nanodiamonds), optical/TEM documentation of PDFs (shocked quartz).

### 10.4 Feather and soft-tissue search (`boneyard.feather-search`, procedure)
Screen-washing plan and handling rules, with sedimentary ancient DNA (sedaDNA) as an option. Practice: keep frozen sediment cold until processed; wet-sieve gently through nested screens (e.g. 2 mm / 1 mm / 0.5 mm); record each bucket's source, volume and mesh in the ledger; handle soft tissue with gloves and mask (modern DNA contamination), photograph in place, keep cold, dark and as-found, and get a conservator's advice. **Identify and date the feather itself:** feather microstructure (barbules, nodes) can narrow the bird group (Dove & Koch 2011, "Microscopy of feathers: a practical guide for forensic feather identification", J. Am. Soc. Trace Evidence Examiners 1:15–61), and direct AMS radiocarbon dating is essential because a feather inside a tusk cavity could be intrusive (much younger). Blue in most birds is **structural** colour from feather nanostructure rather than pigment; fossil feather colour work uses SEM of melanosomes and nanostructure (Vinther et al. 2008, Biology Letters 4:522). sedaDNA option: permafrost sediment preserves DNA of plants and animals without any visible fossil (Willerslev et al. 2003, Science 300:791), including interior Alaska (Haile et al. 2009, PNAS 106:22352) and the Yukon (Murchie et al. 2021, Nature Communications 12:7120). Samples must be taken with clean-room-style protocols and sent to an ancient-DNA lab.

### 10.5 Autonomous site monitoring (`boneyard.site-monitoring`, program)
Computes logger endurance and builds a monitoring plan: air temperature/humidity loggers; ground-temperature thermistor strings in boreholes (following Global Terrestrial Network for Permafrost practice; permafrost is warming globally, Biskaborn et al. 2019, Nature Communications 10:264); time-lapse cameras on thaw faces to catch new exposures; seasonal drone surveys (orthomosaic + elevation model with ground control points; differencing surveys measures face retreat); cold-rated batteries (lithium) and enclosures for −40 °C winters. **Geophysics, honestly:** ground-penetrating radar works well in frozen ground and maps layering, ice wedges, and depth to gravel/bedrock (Conyers 2013, *Ground-Penetrating Radar for Archaeology*, 3rd ed.), but individual bones are usually too small and too similar to the frozen muck to pick out reliably. A magnetometer does **not** detect bone; it detects iron (old dredge debris), burned features and magnetic layers (Aspinall, Gaffney & Schmidt 2008, *Magnetometry for Archaeologists*). Both are best for planning *where* to look and avoiding hazards, not for finding fossils directly.

## 11. CLI (prototype)

```
recipe list      [--cookbooks DIR]
recipe show      <recipe>
recipe validate  <recipe|--all>
recipe cook      <recipe> --set k=v ... [--backend manual|openai] [--kitchen DIR]
recipe answer    <session> --step ID [--file F | stdin]
recipe resume    <session>
recipe plate     <session> --to DIR [--format markdown|json|csv]
recipe pack      <recipe> --out FILE.lineprep [--dish <session>]
recipe unpack    FILE.lineprep --to DIR [--expect HASH] [--force]
recipe export    <recipe> --to skill|prompt|cursor --out PATH
recipe ledger    verify|show|csv <ledger.jsonl> [--photos-root DIR]
recipe utensils
```

## 12. Roadmap

1. **v0.1 (this prototype, Rust):** format, validator, cook engine, manual + OpenAI-compatible backends, 8 utensils, plating, bundles, exports, Boneyard cookbook.
2. **v0.2:** bundle signing (Ed25519), keyed ledger option using KEYSTONE13's HMAC chain, recipe "tasting" tests (fixture inputs + expected utensil outputs) runnable by `recipe test`.
3. **v0.3:** Python port (standard library + Pillow for EXIF) and SCRAWL port (SCRAWL for the deterministic decisions; per ML's rule) with cross-language parity tests on utensil outputs, ledgers and bundles.
4. **v0.4:** GUI ("the kitchen") — a no-install browser page or Tauri desktop app: pick a recipe, fill ingredients in a form, paste answers, click "Serve to table".
5. **v0.5:** MCP server mode; native Anthropic and Gemini backends; import from SKILL.md.
6. **Later:** WASM-sandboxed third-party utensils with per-utensil approval; recipe registry with signed publishers.

## 13. Honest limitations

- A recipe is only as good as its prompts and its AI. Utensils make the exact parts exact; the prose parts still need a human to check.
- Data fencing reduces prompt injection; it doesn't make it impossible.
- The SHA-256 ledger detects edits but cannot prove *who* wrote it, nor detect tail truncation or a full rewrite without an outside head-hash anchor.
- Bundle manifests prove integrity, not authorship, until signing lands.
- Exports to SKILL.md / prompt / Cursor rule carry the instructions but not the utensils' guaranteed exactness: the receiving AI is told what to compute, and may get it wrong.
- Field science: the cookbook is a planning and record-keeping aid. Dating, DNA, and impact-marker work need accredited labs and specialists. Nothing here confirms or refutes the YDIH at The Boneyard.
