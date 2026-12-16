#!/usr/bin/env bash
# Recipe Box offline demo: log two finds, plate, share, export, and catch tampering.
# Uses synthetic sample data and the manual (copy/paste) backend. No AI is called.
set -euo pipefail
cd "$(dirname "$0")/.."
cargo build -q --release
R=./target/release/recipe
rm -rf demo-out kitchen && mkdir -p demo-out
run() { echo; echo "\$ recipe ${*}"; "$R" "$@"; }
sid_of() { sed -n "s/.*(session \([^)]*\)).*/\1/p; s/.*: session \([^ ]*\) is done.*/\1/p" | head -1; }

run validate --all
echo; echo "\$ recipe cook boneyard.log-a-find --ingredients samples/find-001.toml"
OUT=$("$R" cook boneyard.log-a-find --ingredients samples/find-001.toml); echo "$OUT"
S1=$(echo "$OUT" | sid_of)
echo; echo "--- first lines of the prompt to paste into any AI (kitchen/$S1/prompts/catalog.md) ---"
sed -n '1,4p' "kitchen/$S1/prompts/catalog.md"; echo "..."; grep -n -A3 'DATA steps.log.entry>>>' "kitchen/$S1/prompts/catalog.md" | head -4
run answer "$S1" --step catalog --file samples/answers/find-001-catalog.md
run plate "$S1" --to demo-out/table --format all
echo; echo "\$ recipe cook boneyard.log-a-find --ingredients samples/find-002.toml"
OUT=$("$R" cook boneyard.log-a-find --ingredients samples/find-002.toml); echo "$OUT"
run ledger verify demo-out/boneyard-finds.jsonl
run ledger csv demo-out/boneyard-finds.jsonl
run pack boneyard.log-a-find --out demo-out/find-001.recipebox --dish "$S1" --include demo-out/boneyard-finds.jsonl
H=$(unzip -p demo-out/find-001.recipebox MANIFEST.json | sha256sum | cut -d' ' -f1)
run unpack demo-out/find-001.recipebox --to demo-out/received --expect "$H"
echo; echo "--- someone edits the first find's depth in the ledger (19.8 m -> 18.8 m) ---"
sed -i '1s/"depth_m":19.8,/"depth_m":18.8,/' demo-out/boneyard-finds.jsonl
run ledger verify demo-out/boneyard-finds.jsonl || echo "(exit code $?)"
run export boneyard.log-a-find --to skill --out demo-out/skills
run export boneyard.log-a-find --to prompt --out demo-out/log-a-find.prompt.md
