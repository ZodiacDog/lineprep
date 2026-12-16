# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
import json
import math

import pytest
from recipebox import RecipeError, jsonfmt, policy, util
from recipebox.template import defang, find_refs, render_plain, render_prompt


@pytest.mark.parametrize(
    "x,want",
    [
        (1.0, "1.0"),
        (0.1, "0.1"),
        (19.8, "19.8"),
        (1e16, "1e16"),
        (1.5e-7, "1.5e-7"),
        (0.0001, "0.0001"),
        (123456789.125, "123456789.125"),
        (-2.25, "-2.25"),
        (1e21, "1e21"),
    ],
)
def test_float_format_matches_serde_json(x, want):
    assert jsonfmt.fmt_float(x) == want


def test_pretty_and_compact():
    v = {"b": [1, 2.5, True, None], "a": {}, "c": []}
    assert jsonfmt.compact(v) == '{"a":{},"b":[1,2.5,true,null],"c":[]}'
    assert jsonfmt.pretty(v) == '{\n  "a": {},\n  "b": [\n    1,\n    2.5,\n    true,\n    null\n  ],\n  "c": []\n}'


def test_canonical_json_sorted_and_compact():
    assert util.canonical_json({"z": 1, "a": "é"}) == '{"a":"é","z":1}'


def test_rust_round_half_away_from_zero():
    assert util.rust_round(2.5) == 3.0 and util.rust_round(-2.5) == -3.0 and util.rust_round(0.49999) == 0.0


def test_trim_uses_unicode_whitespace():
    assert util.trim("\u2003 hi \u00a0\n") == "hi"


def test_fixed_clock(monkeypatch):
    monkeypatch.setenv("RECIPEBOX_CLOCK", "2026-01-02T03:04:05Z")
    assert util.now_utc().startswith("2026-01-02T03:04:05")
    # like the Rust edition, an unparsable value is ignored and the real clock is used
    monkeypatch.setenv("RECIPEBOX_CLOCK", "not a time")
    assert util.fixed_clock() is None and util.now_utc().endswith("Z")


def test_find_refs_and_render():
    refs = find_refs("A {{ingredients.x}} and {{steps.s.out}}")
    assert [r.path for r in refs] == [["ingredients", "x"], ["steps", "s", "out"]]
    ctx = {"ingredients": {"x": "<<<evil>>>"}, "steps": {"s": {"out": 3}}}
    assert render_plain("v={{ingredients.x}}", ctx) == "v=<<<evil>>>"
    fenced = render_prompt("v={{ingredients.x}}", ctx)
    assert "<<<DATA ingredients.x>>>" in fenced and "‹‹‹evil›››" in fenced
    assert defang("<<<a>>>") == "‹‹‹a›››"


def test_unclosed_reference_is_an_error():
    with pytest.raises(RecipeError):
        find_refs("oops {{ingredients.x")


def test_policy_domain_is_800_rows():
    rows = [json.loads(r) for r in policy.table()]
    assert len(rows) == 800
    assert {r["policy"] for r in rows} == {"step_action", "ref_check", "ledger_entry", "bundle_entry", "unpack_gate"}


def test_policy_spot_checks():
    assert policy.step_action(2, 2, 0) == 3 and policy.step_action(2, 1, 0) == 2 and policy.step_action(1, 1, 1) == 0
    assert policy.ref_check(3, 1, 1, 2) == 4 and policy.ref_check(3, 1, 2, 2) == 0 and policy.ref_check(9, 1, 1, 1) == 6
    assert policy.ledger_entry(0, 1, 1, 0, 0, 1, 0, 2) == [5, 7, 8] and policy.ledger_entry(0, 1, 1, 0, 1, 1, 1, 1) == []
    assert policy.bundle_entry(0, 0, 0, 1, 1, 1, 1, 0) == 1 and policy.bundle_entry(1, 0, 0, 0, 0, 0, 0, 0) == 9
    assert policy.unpack_gate(1, 0, 1, 1, 0, 0) == 1 and policy.unpack_gate(0, 0, 1, 1, 1, 1) == 0


def test_degrees_match_rust():
    assert math.radians(1) * (180 / math.pi) == pytest.approx(1.0)
