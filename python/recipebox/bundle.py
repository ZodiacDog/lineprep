# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Share bundles (recipebox-bundle/1): a ZIP with MANIFEST.json, the recipe and optionally the dish.

The manifest is byte-identical to the one the Rust edition writes for the same inputs, so its SHA-256
can be checked by anyone with either edition.
"""

from __future__ import annotations

import json
import os
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import TOOL_VERSION, RecipeError, jsonfmt
from .policy import DEFAULT, Policy
from .recipe import LoadedRecipe
from .util import now_utc, sha256_hex

BUNDLE_FORMAT = "recipebox-bundle/1"
MAX_FILE = 256 * 1024 * 1024
MAX_TOTAL = 1024 * 1024 * 1024


def safe_bundle_path(p: str) -> bool:
    """Same rule as Rust's Path::components check: relative, forward slashes, no '..', no leading '.'."""
    if not p or p.startswith("/") or "\\" in p or ":" in p:
        return False
    parts = p.split("/")
    if parts[0] == ".":
        return False
    return all(x != ".." for x in parts)


def _collect(d: Path, rel: str, out: dict[str, bytes]) -> None:
    for name in sorted(os.listdir(d), key=os.fsencode):
        if name.startswith("."):
            continue
        p = d / name
        st = os.lstat(p)
        r = f"{rel}/{name}"
        if stat.S_ISLNK(st.st_mode):
            raise RecipeError(f"refusing to pack symlink {p}")
        if stat.S_ISDIR(st.st_mode):
            _collect(p, r, out)
        elif stat.S_ISREG(st.st_mode):
            out[r] = p.read_bytes()


def manifest_bytes(m: dict[str, Any]) -> bytes:
    return jsonfmt.pretty(m, sort_keys=False).encode()


def pack(
    lr: LoadedRecipe, out: str, dish: tuple[dict[str, Any], str] | None = None, extra: list[str] | None = None
) -> tuple[dict[str, Any], str]:
    extra = extra or []
    files: dict[str, bytes] = {}
    _collect(Path(lr.dir), "recipe", files)
    if dish is not None:
        files["dish/dish.json"] = jsonfmt.pretty(dish[0]).encode()
        files["dish/dish.md"] = dish[1].encode()
    if extra and dish is None:
        raise RecipeError("extra files are part of a dish; pass --dish <session> too")
    for p in extra:
        name = os.path.basename(p)
        if not name:
            raise RecipeError(f"bad file {p}")
        key = f"dish/files/{name}"
        if key in files:
            raise RecipeError(f"two extra files are both named {name}")
        try:
            files[key] = Path(p).read_bytes()
        except OSError as e:
            raise RecipeError(f"cannot read {p}: {e.strerror or e}") from e
    m = {
        "format": BUNDLE_FORMAT,
        "created_at": now_utc(),
        "made_with": TOOL_VERSION,
        "recipe_id": lr.recipe.id,
        "recipe_version": lr.recipe.version,
        "recipe_name": lr.recipe.name,
        "includes_dish": dish is not None,
        "files": [{"path": k, "sha256": sha256_hex(files[k]), "bytes": len(files[k])} for k in sorted(files, key=lambda x: x.encode())],
    }
    mb = manifest_bytes(m)
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in [("MANIFEST.json", mb)] + [(k, files[k]) for k in sorted(files, key=lambda x: x.encode())]:
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (0o100644 & 0xFFFF) << 16
            zi.create_system = 3
            zf.writestr(zi, data)
    return m, sha256_hex(mb)


@dataclass
class UnpackReport:
    manifest: dict[str, Any]
    manifest_sha256: str
    written: list[str]


def unpack(bundle: str, to: str, expect: str | None = None, force: bool = False, policy: Policy = DEFAULT) -> UnpackReport:
    try:
        za = zipfile.ZipFile(bundle)
    except (OSError, zipfile.BadZipFile) as e:
        raise RecipeError(f"not a valid .recipebox (ZIP) file: {e}") from e
    with za:
        try:
            with za.open("MANIFEST.json") as f:
                mb = f.read(4 * 1024 * 1024)
        except KeyError as e:
            raise RecipeError("bundle has no MANIFEST.json") from e
        mhash = sha256_hex(mb)
        expect_ok = expect is None or expect.lower() == mhash
        if policy.unpack_gate(int(expect is not None), int(expect_ok), 1, 1, 0, 0) == 1:
            raise RecipeError(f"manifest SHA-256 is {mhash}, but you expected {expect}: this is not the bundle you were sent")
        try:
            manifest = json.loads(mb)
            files_list = manifest["files"]
            fmt = manifest["format"]
            for k in ("created_at", "made_with", "recipe_id", "recipe_version", "recipe_name"):
                if not isinstance(manifest[k], str):
                    raise TypeError(k)
            if not isinstance(manifest["includes_dish"], bool) or not isinstance(files_list, list):
                raise TypeError("files")
            for fe in files_list:
                if not (isinstance(fe["path"], str) and isinstance(fe["sha256"], str) and isinstance(fe["bytes"], int)):
                    raise TypeError("file entry")
        except (ValueError, KeyError, TypeError) as e:
            raise RecipeError(f"MANIFEST.json is not valid: {e}") from e
        if policy.unpack_gate(int(expect is not None), int(expect_ok), int(fmt == BUNDLE_FORMAT), 1, 0, 0) == 2:
            raise RecipeError(f"bundle format '{fmt}' is not {BUNDLE_FORMAT}")
        expected: dict[str, dict[str, Any]] = {}
        total = 0
        for fe in files_list:
            if not safe_bundle_path(fe["path"]):
                raise RecipeError(f"unsafe path in manifest: {fe['path']}")
            if fe["bytes"] > MAX_FILE:
                raise RecipeError(f"{fe['path']} is larger than the {MAX_FILE}-byte limit")
            total += fe["bytes"]
            if fe["path"] in expected:
                raise RecipeError(f"duplicate path in manifest: {fe['path']}")
            expected[fe["path"]] = fe
        if total > MAX_TOTAL:
            raise RecipeError(f"bundle is larger than the {MAX_TOTAL}-byte limit")
        contents: dict[str, bytes] = {}
        for info in za.infolist():
            name = info.filename
            is_manifest = name == "MANIFEST.json"
            safe_dir = info.is_dir() and safe_bundle_path(name.rstrip("/"))
            path_safe = safe_bundle_path(name)
            mode = info.external_attr >> 16 if info.create_system == 3 else 0
            symlink = stat.S_ISLNK(mode)
            fe = expected.get(name)
            data = b""
            size_ok = hash_ok = False
            if not is_manifest and not safe_dir and path_safe and not symlink and fe is not None:
                with za.open(info) as f:
                    data = f.read(fe["bytes"] + 1)
                size_ok = len(data) == fe["bytes"]
                hash_ok = size_ok and sha256_hex(data) == fe["sha256"]
            code = policy.bundle_entry(
                int(is_manifest),
                int(safe_dir),
                int(path_safe),
                int(symlink),
                int(fe is not None),
                int(size_ok),
                int(hash_ok),
                int(name in contents),
            )
            if code == 9:
                continue
            msg = {
                1: f"unsafe path in bundle: {name}",
                2: f"bundle contains a symlink: {name}",
                3: f"{name} is in the bundle but not in its manifest",
                4: f"{name}: size does not match the manifest",
                5: f"{name}: SHA-256 does not match the manifest (the file was changed after packing)",
                6: f"{name} appears twice in the bundle",
            }.get(code)
            if msg:
                raise RecipeError(msg)
            contents[name] = data
    missing = next((p for p in sorted(expected, key=lambda x: x.encode()) if p not in contents), None)
    nonempty = os.path.exists(to) and any(True for _ in os.scandir(to))
    gate = policy.unpack_gate(int(expect is not None), int(expect_ok), 1, int(missing is None), int(nonempty), int(force))
    if gate == 3:
        raise RecipeError(f"{missing} is listed in the manifest but missing from the bundle")
    if gate == 4:
        raise RecipeError(f"{to} is not empty (use --force to unpack into it)")
    written = []
    for p in sorted(contents, key=lambda x: x.encode()):
        dest = os.path.join(to, p)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        Path(dest).write_bytes(contents[p])
        written.append(dest)
    os.makedirs(to, exist_ok=True)
    Path(to, "MANIFEST.json").write_bytes(mb)
    return UnpackReport(manifest, mhash, written)
