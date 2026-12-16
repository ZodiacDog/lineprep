# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Tamper-evident find ledger: a SHA-256 hash chain stored as JSON Lines (same format as the Rust edition).

entry = { seq, recorded_at, prev, payload, hash }
hash  = SHA-256( canonical JSON of { seq, recorded_at, prev, payload } )
prev  = previous entry's hash, or 64 zeros for the first entry.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import RecipeError
from .policy import DEFAULT, Policy
from .util import canonical_json, now_utc, parse_rfc3339, sha256_file, sha256_hex, trim

GENESIS = "0" * 64
NOTE = (
    "A hash chain shows edits, deletions, insertions and reordering. It cannot show that the newest entries were cut "
    "off, or that the whole file was rewritten, unless you compare against a head hash you recorded elsewhere."
)


def entry_hash(seq: int, recorded_at: str, prev: str, payload: Any) -> str:
    return sha256_hex(canonical_json({"seq": seq, "recorded_at": recorded_at, "prev": prev, "payload": payload}).encode())


@dataclass
class VerifyReport:
    ledger: str
    ok: bool
    entries: int
    head: str
    problems: list[str] = field(default_factory=list)
    photos_checked: int = 0
    note: str = NOTE

    def to_json(self) -> dict[str, Any]:
        return {
            "ledger": self.ledger,
            "ok": self.ok,
            "entries": self.entries,
            "head": self.head,
            "problems": self.problems,
            "photos_checked": self.photos_checked,
            "note": self.note,
        }


def _lines(path: str | os.PathLike[str]) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise RecipeError(f"cannot read ledger {path}: {e}") from e
    if not text:
        return []
    parts = text.split("\n")
    if text.endswith("\n"):
        parts.pop()
    return [p[:-1] if p.endswith("\r") else p for p in parts]


def _u64(v: Any) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def verify(path: str | os.PathLike[str], photos_root: str | None = None, policy: Policy = DEFAULT) -> VerifyReport:
    lines = _lines(path)
    problems: list[str] = []
    prev = GENESIS
    head = GENESIS
    photos_checked = 0
    count = 0
    for i, line in enumerate(lines):
        n = i + 1
        if not trim(line):
            for _ in policy.ledger_entry(1, 0, 0, 0, 0, 0, 0, 0):
                problems.append(f"line {n}: blank line inside the ledger")
            continue
        count += 1
        try:
            v = json.loads(line)
        except ValueError as e:
            for _ in policy.ledger_entry(0, 0, 0, 0, 0, 0, 0, 0):
                problems.append(f"line {n}: not valid JSON ({e})")
            continue
        obj = v if isinstance(v, dict) else {}
        seq = _u64(obj.get("seq"))
        rec, p, h = obj.get("recorded_at"), obj.get("prev"), obj.get("hash")
        payload = obj.get("payload")
        if seq is None or not isinstance(rec, str) or not isinstance(p, str) or not isinstance(h, str):
            for _ in policy.ledger_entry(0, 1, 0, 0, 0, 0, 0, 0):
                problems.append(f"line {n}: missing seq, recorded_at, prev or hash")
            continue
        extra = not isinstance(v, dict) or len(v) != 5
        seq_ok = seq == n
        prev_ok = p == prev
        hash_ok = entry_hash(seq, rec, p, payload) == h
        photo_state = 0
        pl = payload if isinstance(payload, dict) else {}
        photo = pl.get("photo") if isinstance(pl.get("photo"), str) else ""
        ph = pl.get("photo_sha256")
        if isinstance(ph, str) and photo:
            pp = Path(photo)
            resolved = Path(photos_root) / pp if photos_root is not None and not pp.is_absolute() else pp
            if resolved.is_file():
                photos_checked += 1
                got, _ = sha256_file(resolved)
                photo_state = 1 if got == ph else 2
        for code in policy.ledger_entry(0, 1, 1, int(extra), int(seq_ok), int(prev_ok), int(hash_ok), photo_state):
            problems.append(
                {
                    4: f"line {n}: unexpected extra fields",
                    5: f"line {n}: seq is {seq}, expected {n} (an entry was removed, inserted or reordered)",
                    6: f"line {n} (seq {seq}): prev link does not match the previous entry's hash (chain broken here)",
                    7: f"line {n} (seq {seq}): content does not match its hash (the entry was edited)",
                }.get(code, f"line {n} (seq {seq}): photo {photo} has changed since it was logged")
            )
        prev = h
        if not problems:
            head = h
    return VerifyReport(str(path), not problems, count, head, problems, photos_checked)


def append(
    path: str | os.PathLike[str], payload: dict[str, Any], recorded_at: str | None = None, policy: Policy = DEFAULT
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise RecipeError("ledger payload must be a JSON object")
    rep = verify(path, None, policy)
    if not rep.ok:
        raise RecipeError(f"refusing to append: ledger {path} does not verify: {'; '.join(rep.problems)}")
    seq = rep.entries + 1
    if recorded_at is not None:
        if parse_rfc3339(recorded_at) is None:
            raise RecipeError(f"recorded_at '{recorded_at}' is not RFC 3339")
        rec = recorded_at
    else:
        rec = now_utc()
    prev = rep.head
    h = entry_hash(seq, rec, prev, payload)
    entry = {"seq": seq, "recorded_at": rec, "prev": prev, "payload": payload, "hash": h}
    parent = Path(path).parent
    if str(parent) not in ("", "."):
        parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(entry) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return entry


def entries(path: str | os.PathLike[str]) -> list[Any]:
    out = []
    for ln in _lines(path):
        if trim(ln):
            try:
                out.append(json.loads(ln))
            except ValueError as e:
                raise RecipeError(f"ledger line is not JSON: {e}") from e
    return out
