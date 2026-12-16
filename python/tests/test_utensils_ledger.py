# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
import json

import pytest
from recipebox import RecipeError, ledger, utensils
from recipebox.exifread import NotFound, read_tags


def test_units_length(work):
    out = utensils.run("units.length", {"value": "65", "from": "ft", "to": "m"})
    assert out["result"] == pytest.approx(19.812) and out["value"] == 65.0
    with pytest.raises(RecipeError, match="is not a number"):
        utensils.run("units.length", {"value": "abc", "from": "ft", "to": "m"})


def test_exif_gps_from_synthetic_photo(work):
    out = utensils.run("exif.read", {"path": "samples/photos/find-001-tusk.jpg"})
    text = json.dumps(out)
    assert "64.84" in text and "-147.72" in text and "SampleCam" in text


def test_exif_photo_without_gps(work):
    out = utensils.run("exif.read", {"path": "samples/photos/find-002-bone.jpg"})
    assert "64.84" not in json.dumps(out)


def test_read_tags_rejects_non_image():
    with pytest.raises((NotFound, RecipeError, ValueError)):
        read_tags(b"not an image at all")


def test_hash_matches_hashlib(work):
    import hashlib

    data = (work / "samples/photos/find-001-tusk.jpg").read_bytes()
    out = utensils.run("hash.sha256", {"path": "samples/photos/find-001-tusk.jpg"})
    assert out["sha256"] == hashlib.sha256(data).hexdigest() and out["bytes"] == len(data)


def test_photogrammetry_and_sampling_and_logger(work):
    p = utensils.run(
        "photogrammetry.plan",
        {"sensor_width_mm": "23.5", "focal_length_mm": "35", "image_width_px": "6000", "distance_mm": "1500", "object_length_mm": "550"},
    )
    assert isinstance(p, dict) and p
    s = utensils.run("sampling.intervals", {"top_cm": "0", "bottom_cm": "7.5", "interval_cm": "2"})
    assert "samples" in json.dumps(s)
    with pytest.raises(RecipeError, match="deeper"):
        utensils.run("sampling.intervals", {"top_cm": "5", "bottom_cm": "1", "interval_cm": "1"})
    c = utensils.run("logger.capacity", {"memory_readings": "32000", "channels": "2", "interval_minutes": "60"})
    assert c


def test_findlog_gps_fallback_and_both_or_neither(work):
    e = utensils.run(
        "findlog.append", {"ledger": "l.jsonl", "find_id": "A", "description": "d", "photo": "samples/photos/find-001-tusk.jpg"}
    )
    assert "exif" in json.dumps(e).lower()
    with pytest.raises(RecipeError, match="both lat and lon"):
        utensils.run("findlog.append", {"ledger": "l.jsonl", "find_id": "B", "description": "d", "lat": "1"})


def test_ledger_chain_and_tamper_detection(work):
    for i in range(3):
        ledger.append("l.jsonl", {"find_id": f"F{i}", "depth_m": 1.5 + i})
    assert ledger.verify("l.jsonl").ok
    lines = (work / "l.jsonl").read_text().splitlines(keepends=True)
    lines[1] = lines[1].replace('"depth_m":2.5', '"depth_m":2.6')
    (work / "l.jsonl").write_text("".join(lines))
    r = ledger.verify("l.jsonl")
    assert not r.ok and r.problems


def test_ledger_detects_deleted_line(work):
    for i in range(3):
        ledger.append("l.jsonl", {"find_id": f"F{i}"})
    lines = (work / "l.jsonl").read_text().splitlines(keepends=True)
    (work / "l.jsonl").write_text(lines[0] + lines[2])
    assert not ledger.verify("l.jsonl").ok


def test_unknown_utensil(work):
    with pytest.raises(RecipeError, match="unknown utensil"):
        utensils.run("no.such", {})
