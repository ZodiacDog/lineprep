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
