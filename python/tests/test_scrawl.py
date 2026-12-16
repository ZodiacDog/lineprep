# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
import json

import pytest
from conftest import cli
from recipebox import policy
from recipebox_scrawl import VM, RosettaMissingError, ScrawlPolicy

try:
    VM()
    HAVE = True
except RosettaMissingError:
    HAVE = False

needs_rosetta = pytest.mark.skipif(not HAVE, reason="rosetta 1.4.0 not installed (set ROSETTA or put it on PATH)")


@needs_rosetta
def test_scrawl_policy_matches_python_on_full_domain():
    sp = ScrawlPolicy()
    assert policy.table(sp) == policy.table()


@needs_rosetta
def test_scrawl_cli_validates_and_detects_tamper(work):
    assert "5 valid" in cli("validate", "--all", module="recipebox_scrawl").stdout
    from recipebox import ledger

    for i in range(2):
        ledger.append("l.jsonl", {"n": i})
    lines = (work / "l.jsonl").read_text().splitlines(keepends=True)
    (work / "l.jsonl").write_text(lines[0].replace('"n":0', '"n":9') + lines[1])
    p = cli("ledger", "verify", "l.jsonl", module="recipebox_scrawl")
    assert p.returncode == 1 and "TAMPERED" in p.stdout


@needs_rosetta
def test_scrawl_vm_rejects_out_of_range_input():
    with pytest.raises(ValueError):
        VM().call("step_action.scrawl", [256, 0, 0])


def test_missing_rosetta_message(monkeypatch, tmp_path):
    monkeypatch.setenv("ROSETTA", str(tmp_path / "nope"))
    p = cli("list", module="recipebox_scrawl", env={"ROSETTA": str(tmp_path / "nope")})
    assert p.returncode == 2 and "ROSETTA" in p.stderr
    assert json.dumps({}) == "{}"
