# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Run Recipe Box's SCRAWL decision programs on the rosetta 1.4.0 VM.

The host writes each call's inputs into the program's '# @inputs-begin' block as compare-and-swap
lines (SCRAWL has no immediate load), runs 'rosetta run', and reads the 'yielded: [...]' line.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PROGRAM_DIR = Path(__file__).resolve().parent / "programs"

# program -> input registers, in the argument order of python/recipebox/policy.py
PROGRAMS: dict[str, list[str]] = {
    "step_action.scrawl": ["R1", "R2", "R3"],
    "ref_check.scrawl": ["R1", "R2", "R3", "R4"],
    "ledger_entry.scrawl": ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"],
    "bundle_entry.scrawl": ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"],
    "unpack_gate.scrawl": ["R1", "R2", "R3", "R4", "R5", "R6"],
}

INSTALL = "cargo install --locked --git https://github.com/ZodiacDog/SCRAWL-v1.1 --tag v1.4.0 --bin rosetta"


class RosettaMissingError(RuntimeError):
    pass


def find_rosetta() -> str:
    env = os.environ.get("ROSETTA")
    if env:
        if os.path.isfile(env):
            return env
        raise RosettaMissingError(f"ROSETTA={env} is not a file")
    found = shutil.which("rosetta")
    if not found:
        raise RosettaMissingError(f"rosetta 1.4.0 not found: install it with\n  {INSTALL}\nor set ROSETTA to its path")
    return found


def run(rosetta: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([rosetta, *args], capture_output=True, text=True, timeout=60, check=False)


def yielded(output: str) -> list[int]:
    m = re.search(r"yielded: \[(.*?)\]", output)
    return [int(x) for x in m.group(1).split(",") if x.strip()] if m else []


def render_inputs(source: str, registers: list[str], values: list[int] | tuple[int, ...]) -> str:
    lines = source.split("\n")
    start, end = lines.index("# @inputs-begin"), lines.index("# @inputs-end")
    if len(registers) != len(values):
        raise ValueError(f"expected {len(registers)} inputs, got {len(values)}")
    sets = []
    for reg, val in zip(registers, values, strict=True):
        if not isinstance(val, int) or val < 0 or val > 255:
            raise ValueError(f"input {reg}={val!r} is outside 0-255")
        if val:
            sets.append(f"R9 = state.compare_and_swap({reg}, expected=0, new={val})")
    return "\n".join(lines[: start + 1] + sets + lines[end:])


class VM:
    """Runs the programs, caching results (the same inputs always give the same yields)."""

    def __init__(self, rosetta: str | None = None) -> None:
        self.rosetta = rosetta or find_rosetta()
        self.sources = {n: (PROGRAM_DIR / n).read_text(encoding="utf-8") for n in PROGRAMS}
        self.cache: dict[tuple[str, tuple[int, ...]], list[int]] = {}
        self.runs = 0

    def call(self, program: str, values: list[int] | tuple[int, ...]) -> list[int]:
        key = (program, tuple(int(v) for v in values))
        if key in self.cache:
            return self.cache[key]
        src = render_inputs(self.sources[program], PROGRAMS[program], key[1])
        fd, path = tempfile.mkstemp(suffix=".scrawl")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(src)
            res = run(self.rosetta, "run", path)
        finally:
            os.unlink(path)
        self.runs += 1
        if res.returncode != 0 or "halted: true" not in res.stdout:
            raise RuntimeError(f"{program} {list(key[1])} did not halt cleanly: {res.stdout} {res.stderr}")
        out = yielded(res.stdout)
        self.cache[key] = out
        return out
