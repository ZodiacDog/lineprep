#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Compile, round-trip and run Recipe Box's SCRAWL decision programs on the real rosetta 1.4.0 VM.

  python3 scrawl/check_scrawl.py [--rust target/debug/recipe] [--write-frames] [--json]

1. Every program: 'rosetta check' (no notes), compile to frames/<name>.syn, decompile and recompile
   (bytes must be identical), the committed frame must match, and the sample inputs in the file must
   give the yields its header documents.
2. All 800 cases of the five policies' domains run on the VM and are compared with
   python/recipebox/policy.py and (with --rust) with 'recipe policy-table' from the Rust edition.
3. 400 extra out-of-range cases (e.g. kind 255, photo 3, flags set to 2) are compared with Python,
   so the programs fail the same way the other editions do outside the normal inputs.
Exits 1 on any mismatch, 2 if rosetta is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from recipebox import policy as P  # noqa: E402
from recipebox_scrawl.vm import PROGRAM_DIR, PROGRAMS, VM, RosettaMissingError, run, yielded  # noqa: E402


def documented_sample(src: str) -> list[int]:
    m = re.search(r"sample inputs yield \[(.*?)\]", src)
    return [int(x) for x in m.group(1).split(",") if x.strip()] if m else [-1]


def check_program(rosetta: str, name: str, write: bool) -> dict[str, Any]:
    path = PROGRAM_DIR / name
    frame_path = HERE / "frames" / name.replace(".scrawl", ".syn")
    check = run(rosetta, "check", str(path))
    original = run(rosetta, "compile", str(path)).stdout.split()
    frame = bytes.fromhex("".join(original)) if original else b""
    if write:
        frame_path.parent.mkdir(exist_ok=True)
        frame_path.write_bytes(frame)
    committed = frame_path.read_bytes() if frame_path.is_file() else b""
    decompiled = run(rosetta, "decompile", str(frame_path)).stdout if committed else ""
    fd, tmp = tempfile.mkstemp(suffix=".scrawl")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(decompiled)
    again = run(rosetta, "compile", tmp).stdout.split()
    os.unlink(tmp)
    round_trip = bool(original) and again == original and committed == frame
    sample = run(rosetta, "run", str(path))
    want = documented_sample(path.read_text(encoding="utf-8"))
    ok = check.returncode == 0 and not check.stderr.strip() and round_trip and sample.returncode == 0 and yielded(sample.stdout) == want
    return {
        "program": name,
        "ok": ok,
        "check": check.stdout.strip().replace(str(PROGRAM_DIR) + os.sep, ""),
        "notes": check.stderr.strip(),
        "frame_bytes": len(frame),
        "round_trip": round_trip,
        "sample_yields": yielded(sample.stdout),
        "documented": want,
    }


def extra_cases() -> list[tuple[str, list[int]]]:
    rng = random.Random(1216)
    vals = [0, 1, 2, 3, 4, 5, 7, 254, 255]
    sizes = {"step_action": 3, "ref_check": 4, "ledger_entry": 8, "bundle_entry": 8, "unpack_gate": 6}
    out = []
    for name, n in sizes.items():
        for _ in range(80):
            out.append((name, [rng.choice(vals) for _ in range(n)]))
    return out


def py_out(name: str, inp: list[int]) -> list[int]:
    r = getattr(P, name)(*inp)
    return r if isinstance(r, list) else [r]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust", help="Rust 'recipe' binary for the three-way table check")
    ap.add_argument("--write-frames", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        vm = VM()
    except RosettaMissingError as e:
        print(e, file=sys.stderr)
        return 2
    programs = [check_program(vm.rosetta, n, a.write_frames) for n in PROGRAMS]
    cases = P.domain()
    extra = extra_cases()

    def on_vm(c: tuple[str, list[int]]) -> list[int]:
        return vm.call(c[0] + ".scrawl", c[1])

    with ThreadPoolExecutor(max_workers=8) as ex:
        vm_out = list(ex.map(on_vm, cases + extra))
    rust_rows: list[dict[str, Any]] | None = None
    if a.rust:
        p = subprocess.run([a.rust, "policy-table"], capture_output=True, text=True, timeout=120, check=True)
        rust_rows = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
    mismatches = []
    for i, (name, inp) in enumerate(cases + extra):
        want = py_out(name, inp)
        got = vm_out[i]
        if got != want:
            mismatches.append(f"{name}{inp}: scrawl {got} python {want}")
        if rust_rows is not None and i < len(cases):
            rr = rust_rows[i] if i < len(rust_rows) else None
            if rr is None or rr["policy"] != name or rr["in"] != inp or rr["out"] != want:
                mismatches.append(f"{name}{inp}: rust {rr} python {want}")
    if rust_rows is not None and len(rust_rows) != len(cases):
        mismatches.append(f"rust table has {len(rust_rows)} rows, python domain {len(cases)}")
    ok = all(p["ok"] for p in programs) and not mismatches
    report = {
        "ok": ok,
        "programs": programs,
        "domain_cases": len(cases),
        "extra_cases": len(extra),
        "three_way": rust_rows is not None,
        "vm_runs": vm.runs,
        "mismatches": mismatches[:50],
    }
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        for p in programs:
            print(
                f"{'OK  ' if p['ok'] else 'FAIL'} {p['check']}; round trip {'ok' if p['round_trip'] else 'FAILED'}; "
                f"sample yields {p['sample_yields']} (documented {p['documented']}){' notes: ' + p['notes'] if p['notes'] else ''}"
            )
        who = "SCRAWL VM, Python and Rust" if rust_rows is not None else "SCRAWL VM and Python"
        print(
            f"{len(cases)} domain cases + {len(extra)} out-of-range cases compared across {who} ({vm.runs} VM runs): "
            f"{len(mismatches)} mismatch(es)"
        )
        for m in mismatches[:50]:
            print("  " + m)
        print("SCRAWL CHECK OK" if ok else "SCRAWL CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
