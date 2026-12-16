# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
import json
import zipfile

from conftest import cli
from recipebox.mock_server import MockServer, completion


def sid(out: str) -> str:
    for line in out.splitlines():
        if "(session " in line:
            return line.split("(session ", 1)[1].split(")")[0]
        if ": session " in line:
            return line.split(": session ", 1)[1].split(" ")[0]
    raise AssertionError(out)


def test_validate_all(work):
    p = cli("validate", "--all")
    assert p.returncode == 0 and "5 recipe(s), 5 valid, 0 invalid" in p.stdout


def test_manual_cook_answer_plate(work):
    p = cli("cook", "boneyard.log-a-find", "--ingredients", "samples/find-001.toml")
    assert p.returncode == 0, p.stderr
    s = sid(p.stdout)
    assert s.startswith("20261216-180000-")
    assert (work / "kitchen" / s / "prompts" / "catalog.md").is_file()
    p = cli("answer", s, "--step", "catalog", "--file", "samples/answers/find-001-catalog.md")
    assert "is done" in p.stdout, p.stderr
    p = cli("plate", s, "--to", "out", "--format", "all")
    assert p.returncode == 0 and len(list((work / "out").iterdir())) == 3
    assert cli("ledger", "verify", "demo-out/boneyard-finds.jsonl").returncode == 0


def test_same_session_twice_is_refused(work):
    assert cli("cook", "boneyard.soil-sampling", "--ingredients", "samples/soil-sampling.toml").returncode == 0
    p = cli("cook", "boneyard.soil-sampling", "--ingredients", "samples/soil-sampling.toml")
    assert p.returncode == 2 and "error:" in p.stderr


def test_pack_unpack_expect_and_tamper(work):
    p = cli("pack", "boneyard.photogrammetry-plan", "--out", "b.recipebox")
    h = p.stdout.split("Manifest SHA-256: ")[1].split()[0]
    assert cli("unpack", "b.recipebox", "--to", "r", "--expect", h).returncode == 0
    bad = cli("unpack", "b.recipebox", "--to", "r2", "--expect", "0" * 64)
    assert bad.returncode == 2 and "not the bundle you were sent" in bad.stderr
    with zipfile.ZipFile(work / "b.recipebox") as z:
        items = [(i.filename, z.read(i)) for i in z.infolist()]
    with zipfile.ZipFile(work / "t.recipebox", "w") as z:
        for n, d in items:
            z.writestr(n, d.replace(b"photo", b"PHOTO") if n == "recipe/recipe.toml" else d)
    t = cli("unpack", "t.recipebox", "--to", "r3")
    assert t.returncode == 2 and "SHA-256 does not match" in t.stderr
    with zipfile.ZipFile(work / "s.recipebox", "w") as z:
        for n, d in items + [("../evil", b"x")]:
            z.writestr(n, d)
    assert "unsafe path" in cli("unpack", "s.recipebox", "--to", "r4").stderr
    assert not (work / "evil").exists()


def test_exports(work):
    assert cli("export", "boneyard.log-a-find", "--to", "skill", "--out", "skills").returncode == 0
    skill = (work / "skills" / "boneyard-log-a-find" / "SKILL.md").read_text()
    assert skill.startswith("---\nname: boneyard-log-a-find\n")
    assert cli("export", "boneyard.log-a-find", "--to", "cursor", "--out", "r.mdc").returncode == 0
    p = cli("export", "boneyard.log-a-find", "--to", "cursor", "--out", "r.mdc")
    assert p.returncode == 2 and "already exists" in p.stderr


def test_openai_backend_against_mock(work):
    with MockServer(200, completion("Mock answer"), 0) as m:
        env = {"RECIPE_AI_BASE_URL": m.base_url, "RECIPE_AI_MODEL": "mock", "RECIPE_AI_API_KEY": "sk-x"}
        p = cli("cook", "boneyard.feather-search", "--ingredients", "samples/feather-search.toml", "--backend", "openai", env=env)
        assert p.returncode == 0 and "is done" in p.stdout, p.stderr
        req = m.seen[0]
        assert req["path"] == "/v1/chat/completions" and req["headers"]["authorization"] == "Bearer sk-x"
        body = json.loads(req["body"])
        assert body["model"] == "mock" and body["messages"][0]["role"] == "system"
        assert "<<<DATA ingredients.area>>>" in body["messages"][1]["content"]


def test_openai_backend_http_error(work):
    with MockServer(500, '{"error":"boom"}', 0) as m:
        env = {"RECIPE_AI_BASE_URL": m.base_url, "RECIPE_AI_MODEL": "mock"}
        p = cli("cook", "boneyard.feather-search", "--ingredients", "samples/feather-search.toml", "--backend", "openai", env=env)
        assert p.returncode == 2 and "HTTP 500" in p.stderr


def test_openai_backend_needs_config(work):
    p = cli("cook", "boneyard.feather-search", "--ingredients", "samples/feather-search.toml", "--backend", "openai")
    assert p.returncode == 2 and "RECIPE_AI" in p.stderr
