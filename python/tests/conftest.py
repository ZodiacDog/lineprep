# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
CLOCK = "2026-12-16T18:00:00Z"


@pytest.fixture
def work(tmp_path, monkeypatch):
    """A temp folder with the example cookbook and samples, a fixed clock and no RECIPE_* settings."""
    shutil.copytree(ROOT / "cookbooks", tmp_path / "cookbooks")
    shutil.copytree(ROOT / "samples", tmp_path / "samples")
    for k in list(os.environ):
        if k.startswith("RECIPE_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("RECIPEBOX_CLOCK", CLOCK)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def cli(*args: str, module: str = "recipebox", env: dict | None = None) -> subprocess.CompletedProcess:
    e = {**os.environ, "PYTHONPATH": str(ROOT / "python"), **(env or {})}
    return subprocess.run([sys.executable, "-m", module, *args], capture_output=True, text=True, env=e, timeout=120)
