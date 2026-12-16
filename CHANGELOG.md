# Changelog

All notable changes to this project. Dates are America/Chicago.

## [1.0.0] - 2026-12-16

First public release. LinePrep was developed under the working name "Recipe Box".

### Added
- **Three editions with the same behaviour:** Rust (`recipe`), Python (`recipe-py`) and SCRAWL
  (`recipe-scrawl`, every engine decision on the rosetta 1.4.0 VM).
- Recipe format `lineprep/1`: typed ingredients (text, number, file, choice), utensil and prompt
  steps, `{{...}}` references, data-fenced prompts, and plating to Markdown, JSON and CSV.
- 8 built-in utensils: `hash.sha256`, `exif.read`, `findlog.append` (falls back to photo GPS),
  `findlog.verify`, `units.length`, `photogrammetry.plan`, `sampling.intervals`, `logger.capacity`.
- Tamper-evident find ledger (SHA-256 hash chain, JSON Lines) with photo re-checks.
- Share bundles (`.lineprep`, format `lineprep-bundle/1`) with a pinned manifest SHA-256 (`--expect`),
  rejection of zip-slip paths, symlinks, unlisted, missing, resized or altered files.
- Backends: manual copy/paste for any AI, and any OpenAI-compatible API.
- Exports: Agent Skills `SKILL.md`, plain prompt file, Cursor rule.
- `recipe utensil` to run one utensil directly; `LINEPREP_CLOCK` for reproducible runs.
- The Boneyard Alaska cookbook (5 recipes) with example data.
- Checks: Rust unit and end-to-end tests, Python pytest suite, `scrawl/check_scrawl.py` (800 policy
  cases + 400 out-of-range cases across three editions), `scripts/parity.py` (69-command
  byte-for-byte comparison of all three editions), GitHub Actions CI.

### Known limitations
See "Honest limitations" in the README.
