#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Cross-language parity check: runs the same script of commands through each edition
(Rust, Python, SCRAWL) in separate folders with a fixed clock, then compares every byte that matters:
stdout/stderr/exit codes, plated files, ledgers, kitchen state, exports, bundle manifests,
cross-edition unpacking (with --expect), tamper detection, the OpenAI-compatible backend (against a
local mock server), utensil outputs and the 800-row decision-policy table.

Usage: python3 scripts/parity.py [--only rust,python,scrawl] [--keep DIR]
Exit code 0 only if every edition agrees on everything.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
from recipebox.mock_server import MockServer, completion  # noqa: E402

CLOCK = "2026-12-16T18:00:00Z"
PY = sys.executable


def editions() -> dict[str, list[str]]:
    rust = os.environ.get("RECIPE_RUST_BIN") or str(ROOT / "target" / "debug" / "recipe")
    return {"rust": [rust], "python": [PY, "-m", "recipebox"], "scrawl": [PY, "-m", "recipebox_scrawl"]}


SCRIPT: list[list[str]] = [
    ["list"],
    ["validate", "--all"],
    ["show", "boneyard.log-a-find"],
    ["utensils"],
    ["cook", "boneyard.log-a-find", "--ingredients", "samples/find-001.toml"],
    ["answer", "@S1", "--step", "catalog", "--file", "samples/answers/find-001-catalog.md"],
    ["plate", "@S1", "--to", "out/table", "--format", "all"],
    ["cook", "boneyard.log-a-find", "--ingredients", "samples/find-002.toml"],
    ["resume", "@S2"],
    ["answer", "@S2", "--step", "catalog", "--file", "samples/answers/example-answer.md"],
    ["plate", "@S2", "--to", "out/table2", "--format", "all"],
    ["ledger", "verify", "demo-out/boneyard-finds.jsonl"],
    ["ledger", "verify", "demo-out/boneyard-finds.jsonl", "--photos-root", "."],
    ["ledger", "csv", "demo-out/boneyard-finds.jsonl"],
    ["ledger", "show", "demo-out/boneyard-finds.jsonl"],
    ["pack", "boneyard.log-a-find", "--out", "out/find-001.recipebox", "--dish", "@S1", "--include", "demo-out/boneyard-finds.jsonl"],
    ["pack", "boneyard.photogrammetry-plan", "--out", "out/photogrammetry.recipebox"],
    ["unpack", "out/find-001.recipebox", "--to", "out/received", "--expect", "@H1"],
    ["unpack", "out/photogrammetry.recipebox", "--to", "out/received-pg"],
    ["unpack", "out/find-001.recipebox", "--to", "out/received", "--expect", "@H1"],
    ["unpack", "out/find-001.recipebox", "--to", "out/wrong", "--expect", "0" * 64],
    ["export", "boneyard.log-a-find", "--to", "skill", "--out", "out/skills"],
    ["export", "boneyard.log-a-find", "--to", "prompt", "--out", "out/log-a-find.prompt.md"],
    ["export", "boneyard.soil-sampling", "--to", "cursor", "--out", "out/rules/soil.mdc"],
    ["export", "boneyard.log-a-find", "--to", "prompt", "--out", "out/log-a-find.prompt.md"],
]
for name in ["photogrammetry-plan", "soil-sampling", "feather-search", "site-monitoring"]:
    step = {"photogrammetry-plan": "checklist", "soil-sampling": "plan", "feather-search": "protocol", "site-monitoring": "plan"}[name]
    tag = "@" + name.upper()
    SCRIPT += [
        ["cook", f"boneyard.{name}", "--ingredients", f"samples/{name}.toml"],
        ["answer", tag, "--step", step, "--file", "samples/answers/example-answer.md"],
        ["plate", tag, "--to", f"out/{name}", "--format", "all"],
    ]
SCRIPT += [
    ["cook", "boneyard.soil-sampling", "--set", "section=x", "--set", "top_cm=50", "--set", "bottom_cm=40"],
    ["cook", "boneyard.soil-sampling", "--set", "section=x"],
    ["cook", "boneyard.nope"],
    ["answer", "@S1", "--step", "catalog", "--file", "samples/answers/example-answer.md"],
    ["validate", "boneyard.log-a-find"],
    ["utensil", "hash.sha256", "--arg", "path=samples/photos/find-001-tusk.jpg"],
    ["utensil", "exif.read", "--arg", "path=samples/photos/find-001-tusk.jpg"],
    ["utensil", "exif.read", "--arg", "path=samples/photos/find-002-bone.jpg"],
    ["utensil", "units.length", "--arg", "value=65", "--arg", "from=ft", "--arg", "to=m"],
    ["utensil", "units.length", "--arg", "value=1", "--arg", "from=in", "--arg", "to=mm"],
    ["utensil", "units.length", "--arg", "value=abc", "--arg", "from=ft", "--arg", "to=m"],
    [
        "utensil",
        "photogrammetry.plan",
        "--arg",
        "sensor_width_mm=23.5",
        "--arg",
        "focal_length_mm=35",
        "--arg",
        "image_width_px=6000",
        "--arg",
        "distance_mm=1500",
        "--arg",
        "object_length_mm=550",
    ],
    [
        "utensil",
        "photogrammetry.plan",
        "--arg",
        "sensor_width_mm=36",
        "--arg",
        "focal_length_mm=24",
        "--arg",
        "image_width_px=8192",
        "--arg",
        "distance_mm=700",
        "--arg",
        "object_length_mm=1234.5",
        "--arg",
        "overlap=0.8",
        "--arg",
        "rings=3",
        "--arg",
        "top_views=5",
    ],
    ["utensil", "sampling.intervals", "--arg", "top_cm=0", "--arg", "bottom_cm=7.5", "--arg", "interval_cm=2"],
    ["utensil", "sampling.intervals", "--arg", "top_cm=3.3", "--arg", "bottom_cm=4.1", "--arg", "interval_cm=0.1", "--arg", "prefix=Z"],
    ["utensil", "logger.capacity", "--arg", "memory_readings=32000", "--arg", "channels=3", "--arg", "interval_minutes=7"],
    [
        "utensil",
        "findlog.append",
        "--arg",
        "ledger=out/u.jsonl",
        "--arg",
        "find_id=U1",
        "--arg",
        "description=one",
        "--arg",
        "photo=samples/photos/find-001-tusk.jpg",
    ],
    [
        "utensil",
        "findlog.append",
        "--arg",
        "ledger=out/u.jsonl",
        "--arg",
        "find_id=U2",
        "--arg",
        "description=two",
        "--arg",
        "lat=1.5",
        "--arg",
        "lon=-2.25",
        "--arg",
        "depth_m=0.1",
    ],
    ["utensil", "findlog.append", "--arg", "ledger=out/u.jsonl", "--arg", "find_id=U3", "--arg", "description=three", "--arg", "lat=1"],
    ["utensil", "findlog.verify", "--arg", "ledger=out/u.jsonl"],
    ["utensil", "no.such"],
    ["@TAMPER"],
    ["ledger", "verify", "demo-out/boneyard-finds.jsonl"],
    ["ledger", "verify", "out/u.jsonl"],
    ["@TAMPER_BUNDLES"],
    ["unpack", "out/t-changed.recipebox", "--to", "out/t1"],
    ["unpack", "out/t-flipped.recipebox", "--to", "out/t1b"],
    ["unpack", "out/t-extra.recipebox", "--to", "out/t2"],
    ["unpack", "out/t-slip.recipebox", "--to", "out/t3"],
    ["unpack", "out/t-missing.recipebox", "--to", "out/t4"],
    ["unpack", "out/t-format.recipebox", "--to", "out/t5"],
    ["@API"],
    ["cook", "boneyard.feather-search", "--ingredients", "samples/feather-search.toml", "--set", "volume_l=33", "--backend", "openai"],
    ["@API_FAIL"],
    ["cook", "boneyard.feather-search", "--ingredients", "samples/feather-search.toml", "--set", "volume_l=44", "--backend", "openai"],
    ["@NOAPI"],
    ["policy-table"],
]


def rewrite_zip(src: Path, dst: Path, mutate) -> None:
    with zipfile.ZipFile(src) as z:
        items = [(i.filename, z.read(i)) for i in z.infolist()]
    items = mutate(items)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in items:
            z.writestr(n, d)


def make_tampered(d: Path) -> None:
    src = d / "out" / "find-001.recipebox"

    def changed(items):
        return [(n, (b + b" ") if n == "recipe/recipe.toml" else b) for n, b in items]

    def fmt(items):
        out = []
        for n, b in items:
            if n == "MANIFEST.json":
                b = b.replace(b"recipebox-bundle/1", b"recipebox-bundle/9")
            out.append((n, b))
        return out

    def flipped(items):
        return [(n, (b"#" + b[1:]) if n == "recipe/recipe.toml" else b) for n, b in items]

    rewrite_zip(src, d / "out" / "t-changed.recipebox", changed)
    rewrite_zip(src, d / "out" / "t-flipped.recipebox", flipped)
    rewrite_zip(src, d / "out" / "t-extra.recipebox", lambda it: it + [("recipe/extra.txt", b"surprise")])
    rewrite_zip(src, d / "out" / "t-slip.recipebox", lambda it: it + [("../evil.txt", b"x")])
    rewrite_zip(src, d / "out" / "t-missing.recipebox", lambda it: [x for x in it if x[0] != "recipe/recipe.toml"])
    rewrite_zip(src, d / "out" / "t-format.recipebox", fmt)


def tree(d: Path) -> dict[str, str]:
    out = {}
    for p in sorted(d.rglob("*")):
        if (
            p.is_file()
            and p.suffix != ".recipebox"
            and "cookbooks" not in p.relative_to(d).parts[:1]
            and "samples" not in p.relative_to(d).parts[:1]
        ):
            data = p.read_bytes().replace(str(d).encode(), b"<WORKDIR>")
            out[str(p.relative_to(d))] = hashlib.sha256(data).hexdigest()
    return out


def run_edition(name: str, cmd: list[str], base: Path) -> dict:
    d = base / name
    d.mkdir(parents=True)
    shutil.copytree(ROOT / "cookbooks", d / "cookbooks")
    shutil.copytree(ROOT / "samples", d / "samples")
    env = {k: v for k, v in os.environ.items() if not k.startswith("RECIPE_")}
    env.update({"RECIPEBOX_CLOCK": CLOCK, "PYTHONPATH": str(ROOT / "python"), "NO_COLOR": "1"})
    vars_: dict[str, str] = {}
    results = []
    mock = None
    api_bodies = []
    for step in SCRIPT:
        if step[0] == "@TAMPER":
            p = d / "demo-out" / "boneyard-finds.jsonl"
            lines = p.read_text().splitlines(keepends=True)
            lines[0] = lines[0].replace('"depth_m":19.8,', '"depth_m":18.8,')
            p.write_text("".join(lines))
            continue
        if step[0] == "@TAMPER_BUNDLES":
            make_tampered(d)
            continue
        if step[0] in ("@API", "@API_FAIL"):
            if mock:
                api_bodies += mock.seen
                mock.__exit__()
            mock = (
                MockServer(200, completion("Mock protocol answer.\nLine two."), 0)
                if step[0] == "@API"
                else MockServer(500, '{"error":{"message":"mock failure"}}', 0)
            )
            mock.__enter__()
            env.update(
                {
                    "RECIPE_AI_BASE_URL": mock.base_url,
                    "RECIPE_AI_MODEL": "mock-model",
                    "RECIPE_AI_API_KEY": "sk-test",
                    "RECIPE_AI_TIMEOUT_SECS": "10",
                }
            )
            continue
        if step[0] == "@NOAPI":
            if mock:
                api_bodies += mock.seen
                mock.__exit__()
            continue
        argv = [vars_.get(a[1:], a) if a.startswith("@") else a for a in step]
        p = subprocess.run(cmd + argv, cwd=d, env=env, capture_output=True, text=True, timeout=120)
        results.append({"argv": argv, "code": p.returncode, "out": p.stdout, "err": p.stderr})
        for line in p.stdout.splitlines():
            if step[0] == "cook" and ("(session " in line or ": session " in line):
                sid = line.split("session ", 1)[1].split(")")[0].split(" ")[0]
                if step[1] == "boneyard.log-a-find":
                    key = "S1" if "S1" not in vars_ else "S2"
                else:
                    key = step[1].split(".", 1)[1].upper()
                vars_.setdefault(key, sid)
            if line.startswith("Manifest SHA-256: ") and "H1" not in vars_:
                vars_["H1"] = line.split(": ", 1)[1]
    api = []
    for b in api_bodies:
        body = json.loads(b["body"])
        api.append({"path": b["path"], "auth": b["headers"].get("authorization"), "body": body})
    manifests = {}
    for z in sorted((d / "out").glob("*.recipebox")):
        with zipfile.ZipFile(z) as zf:
            manifests[z.name] = hashlib.sha256(zf.read("MANIFEST.json")).hexdigest() if "MANIFEST.json" in zf.namelist() else None
    return {"dir": d, "results": results, "tree": tree(d), "api": api, "manifests": manifests, "vars": vars_}


def cross_unpack(runs: dict[str, dict], eds: dict[str, list[str]]) -> list[str]:
    problems = []
    for src, rs in runs.items():
        h = rs["vars"].get("H1")
        bundle = rs["dir"] / "out" / "find-001.recipebox"
        for dst, cmd in eds.items():
            if dst not in runs:
                continue
            to = rs["dir"] / f"x-{dst}"
            p = subprocess.run(
                cmd + ["unpack", str(bundle), "--to", str(to), "--expect", h],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT / "python")},
            )
            if p.returncode != 0:
                problems.append(f"{dst} could not unpack {src}'s bundle: {p.stderr.strip()}")
            elif tree(to) != tree(rs["dir"] / "out" / "received"):
                problems.append(f"{dst} unpacked {src}'s bundle to different bytes")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="rust,python,scrawl")
    ap.add_argument("--keep")
    a = ap.parse_args()
    eds = {k: v for k, v in editions().items() if k in a.only.split(",")}
    base = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix="recipebox-parity-"))
    if a.keep and base.exists():
        shutil.rmtree(base)
    runs = {n: run_edition(n, c, base) for n, c in eds.items()}
    names = list(runs)
    ref = runs[names[0]]
    problems: list[str] = []
    for n in names[1:]:
        o = runs[n]
        for i, (x, y) in enumerate(zip(ref["results"], o["results"], strict=True)):
            for k in ("code", "out", "err"):
                if x[k] != y[k]:
                    problems.append(
                        f"{n} vs {names[0]}: command #{i} {' '.join(x['argv'])}: {k} differs\n--- {names[0]}\n{x[k]}\n--- {n}\n{y[k]}"
                    )
        for k in ("tree", "api", "manifests"):
            if ref[k] != o[k]:
                if k == "tree":
                    diff = sorted(set(ref[k].items()) ^ set(o[k].items()))
                    problems.append(f"{n} vs {names[0]}: files differ: {diff[:12]}")
                else:
                    problems.append(f"{n} vs {names[0]}: {k} differ:\n{ref[k]}\n{o[k]}")
    problems += cross_unpack(runs, eds)
    rows = [ln for ln in ref["results"][-1]["out"].splitlines() if ln]
    nfiles = len(ref["tree"])
    ok_codes = sum(1 for r in ref["results"] if r["code"] == 0)
    print(f"Editions: {', '.join(names)}  (work dir: {base})")
    print(f"Commands run per edition: {len(ref['results'])} ({ok_codes} succeeded, {len(ref['results']) - ok_codes} expected failures)")
    print(f"Output files compared byte-for-byte: {nfiles}; bundle manifests: {len(ref['manifests'])}; API requests: {len(ref['api'])}")
    print(f"Policy table rows: {len(rows)}")
    if problems:
        print(f"\nPARITY FAILED: {len(problems)} problem(s)")
        for p in problems:
            print("\n* " + p[:3000])
        return 1
    print("PARITY OK: every edition produced identical output, files, ledgers, manifests and API requests.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
