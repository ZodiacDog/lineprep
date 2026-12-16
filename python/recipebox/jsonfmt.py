# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""JSON output that matches the Rust edition (serde_json) byte for byte.

serde_json prints floats with the ryu algorithm (shortest round-trip digits, its own rules for when
to switch to exponent notation, and a trailing ".0" on whole numbers). Python's repr gives the same
shortest digits, so we reformat them with ryu's layout rules.
"""

from __future__ import annotations

import json
import math
from decimal import Decimal
from typing import Any


def fmt_float(x: float) -> str:
    if math.isnan(x) or math.isinf(x):
        return "null"
    if x == 0:
        return "-0.0" if math.copysign(1.0, x) < 0 else "0.0"
    sign = "-" if x < 0 else ""
    t = Decimal(repr(abs(x))).as_tuple()
    digits = "".join(str(d) for d in t.digits).lstrip("0") or "0"
    exp = int(t.exponent)
    stripped = digits.rstrip("0")
    exp += len(digits) - len(stripped)
    digits = stripped
    length = len(digits)
    kk = length + exp
    if 0 <= exp and kk <= 16:
        s = digits + "0" * exp + ".0"
    elif 0 < kk <= 16:
        s = digits[:kk] + "." + digits[kk:]
    elif -5 < kk <= 0:
        s = "0." + "0" * (-kk) + digits
    elif length == 1:
        s = digits + "e" + str(kk - 1)
    else:
        s = digits[0] + "." + digits[1:] + "e" + str(kk - 1)
    return sign + s


def _str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def _scalar(v: Any) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return fmt_float(v)
    if isinstance(v, str):
        return _str(v)
    raise TypeError(f"cannot encode {type(v).__name__} as JSON")


def compact(v: Any, sort_keys: bool = True) -> str:
    """No whitespace. With sort_keys this is Recipe Box's canonical JSON."""
    if isinstance(v, dict):
        items = sorted(v.items()) if sort_keys else list(v.items())
        return "{" + ",".join(_str(k) + ":" + compact(x, sort_keys) for k, x in items) + "}"
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(compact(x, sort_keys) for x in v) + "]"
    return _scalar(v)


def pretty(v: Any, sort_keys: bool = True, _level: int = 0) -> str:
    """Two-space indented, like serde_json::to_string_pretty."""
    pad = "  " * (_level + 1)
    end = "  " * _level
    if isinstance(v, dict):
        if not v:
            return "{}"
        items = sorted(v.items()) if sort_keys else list(v.items())
        inner = ",\n".join(pad + _str(k) + ": " + pretty(x, sort_keys, _level + 1) for k, x in items)
        return "{\n" + inner + "\n" + end + "}"
    if isinstance(v, (list, tuple)):
        if not v:
            return "[]"
        inner = ",\n".join(pad + pretty(x, sort_keys, _level + 1) for x in v)
        return "[\n" + inner + "\n" + end + "]"
    return _scalar(v)
