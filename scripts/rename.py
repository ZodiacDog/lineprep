#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Rename the project in one step (dry run unless --apply).

  python3 scripts/rename.py --name "Recipe Card" [--apply]

Derives every spelling from the display name and replaces them across the tree:
  "Recipe Box"  -> display name            "RecipeBox"   -> CamelCase
  "recipe-box"  -> kebab slug (repo name)  "recipebox"   -> compact slug (crate, Python package,
  "RECIPEBOX"   -> upper slug (env vars)                     .recipebox files, format ids)
It also renames paths that contain "recipebox" (python/recipebox -> python/<slug>, ...).
The command names recipe, recipe-py and recipe-scrawl are generic and stay.
BUILD_LOG.md keeps its history; the script appends a dated note there instead.
Afterwards run: cargo build && cargo test && pytest && python scripts/parity.py
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "target", ".venv", "kitchen", "demo-out", "__pycache__", ".pytest_cache", ".ruff_cache", "frames"}
SKIP_FILES = {"BUILD_LOG.md", "Cargo.lock", "rename.py", "RENAMING.md"}
TEXT_EXT = {".rs", ".py", ".toml", ".md", ".yml", ".yaml", ".txt", ".sh", ".scrawl", ".json", ".mdc", ".cfg", ""}


def spellings(name: str) -> list[tuple[str, str]]:
    words = re.findall(r"[A-Za-z0-9]+", name)
    if not words:
        raise SystemExit("the name needs at least one letter or digit")
    compact = "".join(w.lower() for w in words)
    return [
        ("Recipe Box", " ".join(words)),
        ("RecipeBox", "".join(w[:1].upper() + w[1:] for w in words)),
        ("recipe-box", "-".join(w.lower() for w in words)),
        ("RECIPEBOX", compact.upper()),
        ("recipebox", compact),
    ]


def files() -> list[Path]:
    out = []
    for d, dirs, fs in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.endswith(".egg-info")]
        for fn in fs:
            p = Path(d) / fn
            if fn in SKIP_FILES or p.suffix not in TEXT_EXT:
                continue
            out.append(p)
    return sorted(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help='new display name, e.g. "Recipe Card"')
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    a = ap.parse_args()
    pairs = spellings(a.name)
    changed = 0
    for p in files():
        try:
            t = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        n = t
        for old, new in pairs:
            n = n.replace(old, new)
        if n != t:
            changed += 1
            hits = sum(t.count(o) for o, _ in pairs)
            print(f"{'edit' if a.apply else 'would edit'} {p.relative_to(ROOT)} ({hits} occurrence(s))")
            if a.apply:
                p.write_text(n, encoding="utf-8")
    moves = []
    for d, dirs, fs in os.walk(ROOT, topdown=False):
        if any(part in SKIP_DIRS for part in Path(d).relative_to(ROOT).parts):
            continue
        for x in fs + dirs:
            if "recipebox" in x and x not in SKIP_DIRS:
                src = Path(d) / x
                moves.append((src, src.with_name(x.replace("recipebox", pairs[-1][1]))))
    for src, dst in moves:
        print(f"{'move' if a.apply else 'would move'} {src.relative_to(ROOT)} -> {dst.relative_to(ROOT)}")
        if a.apply:
            src.rename(dst)
    if a.apply:
        log = ROOT / "BUILD_LOG.md"
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        with log.open("a", encoding="utf-8") as f:
            f.write(
                f"\n## {stamp} (local time) - Renamed to {pairs[0][1]}\n- scripts/rename.py: "
                + ", ".join(f"{o} -> {nw}" for o, nw in pairs)
                + f"; {changed} files edited, {len(moves)} paths moved.\n"
            )
    print(f"{changed} file(s) and {len(moves)} path(s) {'changed' if a.apply else 'would change'}.")
    if not a.apply:
        print("Dry run. Add --apply to write. Then: cargo build && cargo test && pytest && python scripts/parity.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
