# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Recipe Box, SCRAWL edition.

Every decision the engine makes (what to do with a step, whether a {{reference}} is allowed, what is
wrong with a ledger line, whether a ZIP entry or a whole bundle may be unpacked) is made by SCRAWL
programs running on the real rosetta 1.4.0 VM. Text, hashing, ZIP, HTTP and EXIF work is done by the
Python host (SCRAWL is a register machine with no strings or I/O), so this edition shares that code
with the Python edition.
"""

from .policy import ScrawlPolicy
from .vm import VM, RosettaMissingError

__all__ = ["VM", "RosettaMissingError", "ScrawlPolicy"]
