# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""A recipebox.policy.Policy whose every decision is computed by a SCRAWL program."""

from __future__ import annotations

from recipebox.policy import Policy

from .vm import VM


def _clamp(v: int) -> int:
    # Inputs outside a policy's domain fold to a value with the same meaning (e.g. backend 7 = "not the API").
    return max(0, min(int(v), 255))


class ScrawlPolicy(Policy):
    name = "scrawl"

    def __init__(self, vm: VM | None = None) -> None:
        self._vm = vm

    @property
    def vm(self) -> VM:
        if self._vm is None:
            self._vm = VM()
        return self._vm

    def _one(self, program: str, values: tuple[int, ...]) -> int:
        out = self.vm.call(program, [_clamp(v) for v in values])
        if len(out) != 1:
            raise RuntimeError(f"{program} yielded {out}, expected exactly one value")
        return out[0]

    def step_action(self, kind: int, backend: int, has_output: int) -> int:
        return self._one("step_action.scrawl", (kind, backend, has_output))

    def ref_check(self, head: int, shape_ok: int, context: int, target: int) -> int:
        return self._one("ref_check.scrawl", (head, shape_ok, context, target))

    def ledger_entry(self, *flags: int) -> list[int]:
        return list(self.vm.call("ledger_entry.scrawl", [_clamp(v) for v in flags]))

    def bundle_entry(self, *flags: int) -> int:
        return self._one("bundle_entry.scrawl", flags)

    def unpack_gate(self, *flags: int) -> int:
        return self._one("unpack_gate.scrawl", flags)
