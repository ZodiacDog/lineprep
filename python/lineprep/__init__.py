# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# LinePrep · contributor: Korg (AI assistant)
"""LinePrep: portable, shareable prompt recipes with vetted exact tools ("utensils"), for any AI.

Python edition. Same recipe format, commands, utensils, ledger and bundles as the Rust edition,
and byte-identical plated output (see scripts/parity.py).
"""

__version__ = "1.0.0"
TOOL_VERSION = "LinePrep " + __version__


class RecipeError(Exception):
    """A user-facing error (bad input, invalid recipe, failed verification)."""
