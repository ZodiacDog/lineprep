# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""recipe-scrawl: the Recipe Box command line with every decision made on the SCRAWL VM."""

from __future__ import annotations

import sys

from recipebox.cli import main as py_main

from .policy import ScrawlPolicy
from .vm import RosettaMissingError, find_rosetta


def main(argv: list[str] | None = None) -> None:
    try:
        find_rosetta()
    except RosettaMissingError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
    py_main(argv, policy=ScrawlPolicy())
