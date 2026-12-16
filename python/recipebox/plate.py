# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""Plating: serve a dish as Markdown, JSON or CSV (byte-identical to the Rust edition)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from . import RecipeError, jsonfmt
from .template import value_text
from .util import trim

BQ = "\x60"
F3 = BQ * 3


def csv_field(s: str) -> str:
    if any(c in s for c in ',"\n\r'):
        return '"' + s.replace('"', '""') + '"'
    return s


def _flatten(prefix: str, v: Any, out: list[tuple[str, str]]) -> None:
    if isinstance(v, dict) and v:
        for k in sorted(v):
            _flatten(k if not prefix else f"{prefix}.{k}", v[k], out)
    elif isinstance(v, list) and v:
        for i, x in enumerate(v):
            _flatten(f"{prefix}.{i}", x, out)
    else:
        out.append((prefix, value_text(v)))


def _get(d: Any, *keys: str) -> Any:
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def to_csv(dish: dict[str, Any]) -> str:
    rows = ["section,key,value\n"]

    def row(sec: str, key: str, val: str) -> None:
        rows.append(f"{csv_field(sec)},{csv_field(key)},{csv_field(val)}\n")

    for k in ("title", "session", "started_at", "finished_at", "backend", "model", "made_with"):
        row("meta", k, value_text(dish.get(k)))
    for k in ("id", "name", "version"):
        row("meta", f"recipe.{k}", value_text(_get(dish, "recipe", k)))
    leaves: list[tuple[str, str]] = []
    _flatten("", dish.get("ingredients"), leaves)
    for k, v in leaves:
        row("ingredient", k, v)
    leaves = []
    _flatten("", dish.get("files"), leaves)
    for k, v in leaves:
        row("file", k, v)
    for st in dish.get("steps") or []:
        sid = st.get("id") if isinstance(st.get("id"), str) else ""
        leaves = []
        _flatten("", st.get("output"), leaves)
        for k, v in leaves:
            row(f"step:{sid}", k if k else "output", v)
    return "".join(rows)


def to_markdown(dish: dict[str, Any]) -> str:
    vt = value_text
    m = f"# {vt(dish.get('title'))}\n\n"
    m += "| | |\n|---|---|\n"
    m += f"| Recipe | {vt(_get(dish, 'recipe', 'name'))} ({BQ}{vt(_get(dish, 'recipe', 'id'))}{BQ} v{vt(_get(dish, 'recipe', 'version'))}) |\n"
    m += f"| Session | {vt(dish.get('session'))} |\n| Started | {vt(dish.get('started_at'))} |\n| Finished | {vt(dish.get('finished_at'))} |\n"
    model = vt(dish.get("model"))
    m += f"| AI backend | {vt(dish.get('backend'))}{'' if not model else f' ({model})'} |\n"
    m += f"| Made with | {vt(dish.get('made_with'))} |\n\n"
    m += "## Ingredients\n\n| Ingredient | Value |\n|---|---|\n"
    ings = dish.get("ingredients")
    if isinstance(ings, dict):
        for k in sorted(ings):
            val = vt(ings[k]).replace("|", "\\|").replace("\n", " ")
            h = _get(dish, "files", k, "sha256")
            if isinstance(h, str):
                val += f" (SHA-256 {BQ}{h}{BQ})"
            m += f"| {k} | {val} |\n"
    steps = dish.get("steps")
    if isinstance(steps, list):
        for i, st in enumerate(steps):
            u = st.get("utensil")
            tool = f" — utensil {BQ}{u}{BQ}" if isinstance(u, str) else " — AI step"
            m += f"\n## {i + 1}. {vt(st.get('title'))}{tool}\n\n"
            out = st.get("output")
            if isinstance(out, str):
                m += trim(out) + "\n"
            elif out is None:
                m += "_(not cooked yet)_\n"
            else:
                m += f"{F3}json\n{jsonfmt.pretty(out)}\n{F3}\n"
    return m


def render(dish: dict[str, Any], fmt: str) -> tuple[str, str]:
    if fmt in ("markdown", "md"):
        return to_markdown(dish), "md"
    if fmt == "json":
        return jsonfmt.pretty(dish) + "\n", "json"
    if fmt == "csv":
        return to_csv(dish), "csv"
    raise RecipeError(f"unknown plating format '{fmt}' (markdown, json, csv)")


def serve(dish: dict[str, Any], to: str, fmt: str, force: bool) -> str:
    text, ext = render(dish, fmt)
    os.makedirs(to, exist_ok=True)
    stem = f"{value_text(_get(dish, 'recipe', 'id')).replace('.', '_')}-{value_text(dish.get('session'))}"
    path = os.path.join(to, f"{stem}.{ext}")
    if os.path.exists(path) and not force:
        raise RecipeError(f"{path} already exists (use --force to replace it)")
    Path(path).write_text(text, encoding="utf-8", newline="\n")
    return path


def ledger_csv(entries: list[Any]) -> str:
    cols = ("find_id", "description", "depth_m", "layer", "lat", "lon", "photo", "photo_sha256", "finder", "notes")
    s = "seq,recorded_at," + ",".join(cols) + ",prev,hash\n"
    for e in entries:
        row = [value_text(_get(e, "seq")), value_text(_get(e, "recorded_at"))]
        row += [value_text(_get(e, "payload", c)) for c in cols]
        row += [value_text(_get(e, "prev")), value_text(_get(e, "hash"))]
        s += ",".join(csv_field(x) for x in row) + "\n"
    return s
