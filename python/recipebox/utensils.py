# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""The fixed, vetted set of built-in utensils (same names, arguments and results as the Rust edition).

There is deliberately no utensil that runs scripts, shells, or code supplied by a recipe.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import RecipeError, exifread
from .policy import DEFAULT, Policy
from .util import round_to, rust_round, sha256_file, trim


@dataclass(frozen=True)
class Arg:
    name: str
    required: bool
    help: str


@dataclass(frozen=True)
class UtensilSpec:
    name: str
    summary: str
    args: tuple[Arg, ...]


def _a(name: str, required: bool, help: str) -> Arg:
    return Arg(name, required, help)


CATALOG: tuple[UtensilSpec, ...] = (
    UtensilSpec("hash.sha256", "SHA-256 fingerprint of a file.", (_a("path", True, "file to hash"),)),
    UtensilSpec(
        "exif.read",
        "Camera, capture time and GPS position (decimal degrees) from a photo's EXIF data.",
        (_a("path", True, "photo file (JPEG, TIFF, HEIF, PNG, WebP)"),),
    ),
    UtensilSpec(
        "findlog.append",
        "Append a find to a tamper-evident SHA-256 hash-chained ledger (JSON Lines). Refuses to append to a broken ledger.",
        (
            _a("ledger", True, "ledger file (created if missing)"),
            _a("find_id", True, "field id of the find"),
            _a("description", True, "what was found"),
            _a("depth_m", False, "depth in metres"),
            _a("layer", False, "layer or context"),
            _a("lat", False, "latitude, decimal degrees"),
            _a("lon", False, "longitude, decimal degrees"),
            _a("photo", False, "photo file; its SHA-256 is recorded"),
            _a("finder", False, "who found it"),
            _a("notes", False, "free notes"),
            _a("recorded_at", False, "timestamp override (RFC 3339); default now (UTC)"),
        ),
    ),
    UtensilSpec(
        "findlog.verify",
        "Re-check every link of a find ledger: edits, deletions, insertions, reordering, and photos changed since logging.",
        (_a("ledger", True, "ledger file"), _a("photos_root", False, "folder that relative photo paths are resolved against")),
    ),
    UtensilSpec(
        "units.length",
        "Exact length conversion between mm, cm, m, km, in, ft, yd.",
        (_a("value", True, "number"), _a("from", True, "unit"), _a("to", True, "unit")),
    ),
    UtensilSpec(
        "photogrammetry.plan",
        "Field of view, footprint, ground sample distance and photos per ring for a target overlap.",
        (
            _a("sensor_width_mm", True, "camera sensor width, mm"),
            _a("focal_length_mm", True, "lens focal length, mm"),
            _a("image_width_px", True, "image width, pixels"),
            _a("distance_mm", True, "camera-to-object distance, mm"),
            _a("object_length_mm", True, "longest dimension of the object, mm"),
            _a("overlap", False, "fraction shared by neighbouring photos, 0.5-0.95 (default 0.7)"),
            _a("rings", False, "number of camera rings at different heights (default 3)"),
            _a("top_views", False, "extra photos from above (default 4)"),
        ),
    ),
    UtensilSpec(
        "sampling.intervals",
        "Contiguous sample-interval table (ids with top/bottom depths) for a sediment section.",
        (
            _a("top_cm", True, "top of the section, cm"),
            _a("bottom_cm", True, "bottom of the section, cm"),
            _a("interval_cm", True, "sample thickness, cm"),
            _a("prefix", False, "sample id prefix (default S)"),
        ),
    ),
    UtensilSpec(
        "logger.capacity",
        "How long a data logger runs before its memory fills.",
        (
            _a("memory_readings", True, "total readings the logger can store"),
            _a("channels", True, "readings taken per interval (sensors)"),
            _a("interval_minutes", True, "minutes between readings"),
        ),
    ),
)


def spec(name: str) -> UtensilSpec | None:
    return next((u for u in CATALOG if u.name == name), None)


def parse_f64(s: str) -> float | None:
    """Rust's str::parse::<f64>: no spaces or underscores."""
    if not s or s != s.strip() or "_" in s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _num(args: dict[str, str], k: str) -> float:
    if k not in args:
        raise RecipeError(f"missing argument '{k}'")
    s = args[k]
    v = parse_f64(trim(s))
    if v is None:
        raise RecipeError(f"argument '{k}' = '{s}' is not a number")
    if not math.isfinite(v):
        raise RecipeError(f"argument '{k}' must be finite")
    return v


def _num_or(args: dict[str, str], k: str, d: float) -> float:
    return _num(args, k) if k in args else d


def _text(args: dict[str, str], k: str) -> str:
    if k not in args:
        raise RecipeError(f"missing argument '{k}'")
    return args[k]


def run(name: str, raw: dict[str, str], policy: Policy = DEFAULT) -> Any:
    sp = spec(name)
    if sp is None:
        raise RecipeError(f"unknown utensil '{name}'")
    args = {k: v for k, v in raw.items() if v.strip()}
    for ar in sp.args:
        if ar.required and ar.name not in args:
            raise RecipeError(f"utensil '{name}' needs argument '{ar.name}'")
    if name == "hash.sha256":
        p = _text(args, "path")
        h, n = sha256_file(p)
        return {"path": p, "sha256": h, "bytes": n}
    if name == "exif.read":
        return exif_read(_text(args, "path"))
    if name == "findlog.append":
        from . import ledger

        payload: dict[str, Any] = {}
        for k in ("find_id", "description", "layer", "finder", "notes"):
            if k in args:
                payload[k] = trim(args[k])
        for k in ("depth_m", "lat", "lon"):
            if k in args:
                payload[k] = _num(args, k)
        if "lat" in payload and not -90.0 <= payload["lat"] <= 90.0:
            raise RecipeError(f"lat {payload['lat']} is out of range")
        if "lon" in payload and not -180.0 <= payload["lon"] <= 180.0:
            raise RecipeError(f"lon {payload['lon']} is out of range")
        if ("lat" in payload) != ("lon" in payload):
            raise RecipeError("give both lat and lon, or neither")
        if "lat" in payload:
            payload["gps_source"] = "entered by hand"
        if "photo" in args:
            p = args["photo"]
            h, n = sha256_file(p)
            payload["photo"] = p
            payload["photo_sha256"] = h
            payload["photo_bytes"] = n
            ex = exif_read(p)
            if isinstance(ex.get("datetime_original"), str):
                payload["photo_taken"] = ex["datetime_original"]
            if "lat" not in payload and isinstance(ex.get("gps"), dict):
                la, lo = ex["gps"].get("lat"), ex["gps"].get("lon")
                if isinstance(la, float) and isinstance(lo, float):
                    payload["lat"] = la
                    payload["lon"] = lo
                    payload["gps_source"] = "photo EXIF"
        entry = ledger.append(_text(args, "ledger"), payload, args.get("recorded_at"))
        return {"ledger": _text(args, "ledger"), "entry": entry, "head": entry["hash"], "seq": entry["seq"]}
    if name == "findlog.verify":
        from . import ledger

        return ledger.verify(_text(args, "ledger"), args.get("photos_root"), policy).to_json()
    if name == "units.length":
        v = _num(args, "value")
        frm, to = _text(args, "from"), _text(args, "to")
        return {"value": v, "from": frm, "to": to, "result": convert_length(v, frm, to)}
    if name == "photogrammetry.plan":
        return _photogrammetry(args)
    if name == "sampling.intervals":
        return _sampling(args)
    if name == "logger.capacity":
        mem, ch, iv = _num(args, "memory_readings"), _num(args, "channels"), _num(args, "interval_minutes")
        if mem <= 0.0 or ch < 1.0 or iv <= 0.0:
            raise RecipeError("memory_readings and interval_minutes must be > 0 and channels >= 1")
        per_day = ch * 1440.0 / iv
        days = mem / per_day
        return {
            "readings_per_day": round_to(per_day, 3),
            "days": round_to(days, 2),
            "whole_days": float(math.floor(days)),
            "years": round_to(days / 365.25, 3),
        }
    raise RecipeError(f"utensil '{name}' is declared but not implemented")


_METRES = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048, "yd": 0.9144}


def metres_per(unit: str) -> float:
    u = "".join(c.lower() if c.isascii() else c for c in trim(unit))
    if u not in _METRES:
        raise RecipeError(f"unknown length unit '{u}' (use mm, cm, m, km, in, ft, yd)")
    return _METRES[u]


def convert_length(v: float, frm: str, to: str) -> float:
    return round_to(v * metres_per(frm) / metres_per(to), 9)


def _photogrammetry(args: dict[str, str]) -> dict[str, Any]:
    sw, f, px = _num(args, "sensor_width_mm"), _num(args, "focal_length_mm"), _num(args, "image_width_px")
    d, length = _num(args, "distance_mm"), _num(args, "object_length_mm")
    overlap, rings, top = _num_or(args, "overlap", 0.7), _num_or(args, "rings", 3.0), _num_or(args, "top_views", 4.0)
    if sw <= 0.0 or f <= 0.0 or px < 1.0 or d <= 0.0 or length <= 0.0:
        raise RecipeError("sizes and distances must be positive")
    if not 0.5 <= overlap <= 0.95:
        raise RecipeError("overlap must be between 0.5 and 0.95")
    if not 1.0 <= rings <= 10.0 or not 0.0 <= top <= 50.0:
        raise RecipeError("rings must be 1-10 and top_views 0-50")
    hfov = 2.0 * math.atan(sw / (2.0 * f))
    hfov_deg = hfov * (180.0 / math.pi)
    footprint = sw * d / f
    gsd = footprint / px
    step_deg = hfov_deg * (1.0 - overlap)
    per_ring = float(math.ceil(360.0 / step_deg))
    fill = length / footprint
    sections = float(math.ceil(fill / 0.8)) if fill > 0.8 else 1.0
    total = (per_ring * rust_round(rings) + rust_round(top)) * sections
    return {
        "horizontal_fov_deg": round_to(hfov_deg, 3),
        "footprint_width_mm": round_to(footprint, 1),
        "ground_sample_distance_mm_per_px": round_to(gsd, 4),
        "angular_step_deg": round_to(step_deg, 3),
        "photos_per_ring": per_ring,
        "rings": rust_round(rings),
        "top_views": rust_round(top),
        "object_fills_frame_fraction": round_to(fill, 3),
        "sections_needed": sections,
        "total_photos": total,
        "note": (
            "Object is wider than about 80% of the frame at this distance: capture it in overlapping sections, or step back (coarser detail)."
            if sections > 1.0
            else "Object fits in the frame at this distance."
        ),
    }


def _sampling(args: dict[str, str]) -> dict[str, Any]:
    top, bottom, step = _num(args, "top_cm"), _num(args, "bottom_cm"), _num(args, "interval_cm")
    prefix = args.get("prefix", "S")
    if bottom <= top:
        raise RecipeError("bottom_cm must be deeper (larger) than top_cm")
    if step <= 0.0:
        raise RecipeError("interval_cm must be > 0")
    q = math.ceil((bottom - top) / step - 1e-9)
    n = max(int(q), 0)
    if n > 2000:
        raise RecipeError(f"{n} samples is too many for one plan (max 2000)")
    width = max(len(str(n)), 3)
    rows = []
    for i in range(n):
        t = round_to(top + step * float(i), 4)
        b = round_to(min(top + step * float(i + 1), bottom), 4)
        rows.append({"id": f"{prefix}-{i + 1:0{width}d}", "top_cm": t, "bottom_cm": b})
    return {"count": n, "top_cm": top, "bottom_cm": bottom, "interval_cm": step, "samples": rows}


def exif_read(path: str) -> dict[str, Any]:
    sha, size = sha256_file(path)
    data = Path(path).read_bytes()
    try:
        tags = exifread.read_tags(data)
    except exifread.NotFound:
        return {"path": path, "sha256": sha, "bytes": size, "has_exif": False, "gps": None}
    except RecipeError as e:
        raise RecipeError(f"cannot read EXIF from {path}: {e}") from e
    lat = exifread.rational_triplet(tags, 0x0002)
    lon = exifread.rational_triplet(tags, 0x0004)
    gps: Any = None
    if lat is not None and lon is not None:
        if exifread.ascii_first(tags, 0x0001) == "S":
            lat = -lat
        if exifread.ascii_first(tags, 0x0003) == "W":
            lon = -lon
        alt = None
        if 0x0006 in tags and tags[0x0006][0] == 5 and tags[0x0006][1] and tags[0x0006][1][0][1] != 0:
            n_, d_ = tags[0x0006][1][0]
            alt = n_ / d_
        below = 0x0005 in tags and tags[0x0005][0] in (1, 3, 4, 7) and tags[0x0005][1][:1] == [1]
        if alt is not None and below:
            alt = -alt
        gps = {"lat": round_to(lat, 7), "lon": round_to(lon, 7), "alt_m": None if alt is None else round_to(alt, 2)}
    return {
        "path": path,
        "sha256": sha,
        "bytes": size,
        "has_exif": True,
        "make": exifread.ascii_first(tags, 0x010F),
        "model": exifread.ascii_first(tags, 0x0110),
        "datetime_original": exifread.ascii_first(tags, 0x9003),
        "gps": gps,
    }
