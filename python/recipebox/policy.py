# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Recipe Box decision policies (identical to rust/src/policy.rs and scrawl/*.scrawl).

The engine asks a Policy object for every decision. The default Policy computes them in Python;
the SCRAWL edition substitutes one that runs the SCRAWL programs on the rosetta VM.
"""

from __future__ import annotations

import json


def step_action(kind: int, backend: int, has_output: int) -> int:
    if has_output:
        return 0
    if kind == 1:
        return 1
    if kind == 2:
        return 3 if backend == 2 else 2
    return 4


def ref_check(head: int, shape_ok: int, context: int, target: int) -> int:
    if head == 1:
        return 0 if shape_ok else 1
    if head == 2:
        return 0 if shape_ok else 2
    if head == 3:
        if target == 0:
            return 3
        if target == 2 and context == 1:
            return 4
        return 0
    if head == 4:
        return 0 if shape_ok else 5
    return 6


def ledger_entry(blank: int, parse_ok: int, fields_ok: int, extra: int, seq_ok: int, prev_ok: int, hash_ok: int, photo: int) -> list[int]:
    if blank:
        return [1]
    if not parse_ok:
        return [2]
    if not fields_ok:
        return [3]
    v = []
    if extra:
        v.append(4)
    if not seq_ok:
        v.append(5)
    if not prev_ok:
        v.append(6)
    if not hash_ok:
        v.append(7)
    if photo >= 2:
        v.append(8)
    return v


def bundle_entry(
    is_manifest: int, safe_dir: int, path_safe: int, symlink: int, listed: int, size_ok: int, hash_ok: int, duplicate: int
) -> int:
    if is_manifest or safe_dir:
        return 9
    if not path_safe:
        return 1
    if symlink:
        return 2
    if not listed:
        return 3
    if not size_ok:
        return 4
    if not hash_ok:
        return 5
    if duplicate:
        return 6
    return 0


def unpack_gate(expect_given: int, expect_ok: int, format_ok: int, all_present: int, target_nonempty: int, force: int) -> int:
    if expect_given and not expect_ok:
        return 1
    if not format_ok:
        return 2
    if not all_present:
        return 3
    if target_nonempty and not force:
        return 4
    return 0


class Policy:
    """Decision maker used by the engine. Subclass to make decisions elsewhere (e.g. on the SCRAWL VM)."""

    name = "python"

    def step_action(self, kind: int, backend: int, has_output: int) -> int:
        return step_action(kind, backend, has_output)

    def ref_check(self, head: int, shape_ok: int, context: int, target: int) -> int:
        return ref_check(head, shape_ok, context, target)

    def ledger_entry(self, *flags: int) -> list[int]:
        return ledger_entry(*flags)

    def bundle_entry(self, *flags: int) -> int:
        return bundle_entry(*flags)

    def unpack_gate(self, *flags: int) -> int:
        return unpack_gate(*flags)


DEFAULT = Policy()


def domain() -> list[tuple[str, list[int]]]:
    """Every case of every policy, in the same order as the Rust edition."""
    cases: list[tuple[str, list[int]]] = []
    for kind in range(4):
        for backend in range(1, 4):
            for h in range(2):
                cases.append(("step_action", [kind, backend, h]))
    for head in range(6):
        for shape in range(2):
            for ctx in range(1, 3):
                for target in range(3):
                    cases.append(("ref_check", [head, shape, ctx, target]))
    for bits in range(128):
        for photo in range(3):
            cases.append(("ledger_entry", [(bits >> i) & 1 for i in range(7)] + [photo]))
    for bits in range(256):
        cases.append(("bundle_entry", [(bits >> i) & 1 for i in range(8)]))
    for bits in range(64):
        cases.append(("unpack_gate", [(bits >> i) & 1 for i in range(6)]))
    return cases


def table(policy: Policy = DEFAULT) -> list[str]:
    rows = []
    for name, inp in domain():
        res = getattr(policy, name)(*inp)
        out = res if isinstance(res, list) else [res]
        rows.append(json.dumps({"in": inp, "out": out, "policy": name}, separators=(",", ":")))
    return rows
