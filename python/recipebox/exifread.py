# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""A small, pure-Python EXIF reader for camera, capture time and GPS.

Reads EXIF from JPEG (APP1), TIFF, PNG (eXIf chunk) and WebP (EXIF chunk). HEIF/HEIC is not
supported in the Python edition (the Rust edition reads it). Only the tags Recipe Box uses are decoded.
"""

from __future__ import annotations

import struct
from typing import Any

from . import RecipeError

TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


class NotFound(Exception):
    pass


def _tiff_from_container(data: bytes) -> bytes:
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 4 <= len(data):
            if data[i] != 0xFF:
                raise NotFound()
            marker = data[i + 1]
            if marker in (0xD9, 0xDA):
                break
            if marker == 0x01 or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            (seglen,) = struct.unpack(">H", data[i + 2 : i + 4])
            seg = data[i + 4 : i + 2 + seglen]
            if marker == 0xE1 and seg[:6] == b"Exif\x00\x00":
                return seg[6:]
            i += 2 + seglen
        raise NotFound()
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return data
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        i = 8
        while i + 8 <= len(data):
            (n,) = struct.unpack(">I", data[i : i + 4])
            ctype = data[i + 4 : i + 8]
            if ctype == b"eXIf":
                return data[i + 8 : i + 8 + n]
            if ctype == b"IEND":
                break
            i += 12 + n
        raise NotFound()
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        i = 12
        while i + 8 <= len(data):
            ctype = data[i : i + 4]
            (n,) = struct.unpack("<I", data[i + 4 : i + 8])
            if ctype == b"EXIF":
                chunk = data[i + 8 : i + 8 + n]
                return chunk[6:] if chunk[:6] == b"Exif\x00\x00" else chunk
            i += 8 + n + (n & 1)
        raise NotFound()
    raise RecipeError("unknown image format (EXIF is read from JPEG, TIFF, PNG and WebP in the Python edition)")


def _read_ifd(t: bytes, off: int, bo: str) -> dict[int, tuple[int, list[Any]]]:
    if off + 2 > len(t):
        raise RecipeError("EXIF IFD offset out of range")
    (n,) = struct.unpack(bo + "H", t[off : off + 2])
    out: dict[int, tuple[int, list[Any]]] = {}
    for k in range(n):
        e = off + 2 + 12 * k
        if e + 12 > len(t):
            raise RecipeError("truncated EXIF IFD")
        tag, typ, count = struct.unpack(bo + "HHI", t[e : e + 8])
        size = TYPE_SIZES.get(typ)
        if size is None:
            continue
        total = size * count
        if total <= 4:
            raw = t[e + 8 : e + 8 + total]
        else:
            (voff,) = struct.unpack(bo + "I", t[e + 8 : e + 12])
            if voff + total > len(t):
                raise RecipeError("EXIF value out of range")
            raw = t[voff : voff + total]
        vals: list[Any]
        if typ in (1, 7):
            vals = list(raw)
        elif typ == 2:
            vals = [raw]
        elif typ == 3:
            vals = list(struct.unpack(bo + "H" * count, raw))
        elif typ == 4:
            vals = list(struct.unpack(bo + "I" * count, raw))
        elif typ == 5:
            nums = struct.unpack(bo + "I" * (2 * count), raw)
            vals = [(nums[2 * j], nums[2 * j + 1]) for j in range(count)]
        else:
            vals = []
        out[tag] = (typ, vals)
    return out


def read_tags(data: bytes) -> dict[int, tuple[int, list[Any]]]:
    """Merged tags of IFD0 plus its Exif and GPS sub-IFDs (what kamadak-exif calls In::PRIMARY)."""
    t = _tiff_from_container(data)
    if t[:2] == b"II":
        bo = "<"
    elif t[:2] == b"MM":
        bo = ">"
    else:
        raise RecipeError("bad EXIF byte order")
    (ifd0,) = struct.unpack(bo + "I", t[4:8])
    tags = _read_ifd(t, ifd0, bo)
    merged = dict(tags)
    for ptr in (0x8769, 0x8825):
        if ptr in tags and tags[ptr][1]:
            merged.update(_read_ifd(t, int(tags[ptr][1][0]), bo))
    return merged


def ascii_first(tags: dict[int, tuple[int, list[Any]]], tag: int) -> str | None:
    from .util import trim

    if tag not in tags or tags[tag][0] != 2 or not tags[tag][1]:
        return None
    raw: bytes = tags[tag][1][0]
    first = raw.split(b"\x00")[0]
    return trim(first.decode("utf-8", errors="replace"))


def rational_triplet(tags: dict[int, tuple[int, list[Any]]], tag: int) -> float | None:
    if tag not in tags or tags[tag][0] != 5:
        return None
    v = tags[tag][1]
    if len(v) >= 3 and all(d != 0 for _, d in v):
        return v[0][0] / v[0][1] + (v[1][0] / v[1][1]) / 60.0 + (v[2][0] / v[2][1]) / 3600.0
    return None
