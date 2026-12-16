# Recipe Box — Build Log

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
