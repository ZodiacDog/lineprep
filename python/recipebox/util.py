# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Shared helpers: hashing, time, Rust-compatible rounding and trimming."""

from __future__ import annotations

import hashlib
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import jsonfmt

# Unicode White_Space, which is what Rust's str::trim removes (Python's strip() also removes \x1c-\x1f).
_RUST_WS = "\t\n\x0b\x0c\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"


def trim(s: str) -> str:
    return s.strip(_RUST_WS)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | os.PathLike[str]) -> tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    try:
        f = open(path, "rb")
    except OSError as e:
        from . import RecipeError

        raise RecipeError(f"cannot open {path}: {e.strerror or e}") from e
    with f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
            n += len(b)
    return h.hexdigest(), n


def canonical_json(v: object) -> str:
    return jsonfmt.compact(v)


_RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")


def parse_rfc3339(t: str) -> datetime | None:
    if not _RFC3339.match(t):
        return None
    s = t[:10] + "T" + t[11:]
    if s[-1] in "Zz":
        s = s[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def fixed_clock() -> str | None:
    t = os.environ.get("RECIPEBOX_CLOCK")
    if t and parse_rfc3339(t):
        return t
    return None


def now_utc() -> str:
    t = fixed_clock()
    if t:
        return t
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rust_round(x: float) -> float:
    """f64::round: halves away from zero."""
    a = abs(x)
    f = math.floor(a)
    r = f + 1.0 if a - f >= 0.5 else f
    return math.copysign(r, x)


def round_to(x: float, places: int) -> float:
    m = 10.0**places
    return rust_round(x * m) / m


def dbg_list(items: list[str] | tuple[str, ...]) -> str:
    """Rust's {:?} for a list of strings."""
    return "[" + ", ".join('"' + s + '"' for s in items) + "]"


def display(p: str | Path) -> str:
    return str(p)
