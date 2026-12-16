# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""The cook engine: runs a recipe's steps in order inside a kitchen session (same behaviour as the Rust edition)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import timezone
from pathlib import Path
from typing import Any

from . import TOOL_VERSION, RecipeError, jsonfmt, template, utensils
from . import backend as backend_mod
from . import recipe as recipe_mod
from .backend import Backend
from .policy import DEFAULT, Policy
from .recipe import LoadedRecipe
from .template import FENCE_RULE
from .util import canonical_json, fixed_clock, now_utc, parse_rfc3339, sha256_file, sha256_hex, trim

SESSION_FORMAT = "recipebox-session/1"
DISH_FORMAT = "recipebox-dish/1"


def _sorted(v: Any) -> Any:
    """serde_json maps (BTreeMap / Value objects) serialize with keys in byte order."""
    if isinstance(v, dict):
        return {k: _sorted(v[k]) for k in sorted(v, key=lambda x: x.encode())}
    if isinstance(v, list):
        return [_sorted(x) for x in v]
    return v


@dataclass
class Session:
    id: str
    recipe_dir: str
    recipe_id: str
    recipe_version: str
    backend: str
    model: str | None
    started_at: str
    finished_at: str | None
    status: str
    waiting_on: str | None
    ingredients: dict[str, Any]
    files: dict[str, Any]
    outputs: dict[str, Any]
    log: list[str] = field(default_factory=list)
    format: str = SESSION_FORMAT

    def to_json(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "id": self.id,
            "recipe_dir": self.recipe_dir,
            "recipe_id": self.recipe_id,
            "recipe_version": self.recipe_version,
            "backend": self.backend,
            "model": self.model,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "status": self.status,
            "waiting_on": self.waiting_on,
            "ingredients": _sorted(self.ingredients),
            "files": _sorted(self.files),
            "outputs": _sorted(self.outputs),
            "log": self.log,
        }

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Session:
        return cls(
            d["id"],
            d["recipe_dir"],
            d["recipe_id"],
            d["recipe_version"],
            d["backend"],
            d.get("model"),
            d["started_at"],
            d.get("finished_at"),
            d["status"],
            d.get("waiting_on"),
            d["ingredients"],
            d["files"],
            d["outputs"],
            list(d.get("log", [])),
            d["format"],
        )


@dataclass
class Outcome:
    done: bool
    step: str | None = None
    prompt_file: str | None = None


class Kitchen:
    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = str(root)

    def session_dir(self, sid: str) -> str:
        return os.path.join(self.root, sid)

    def load(self, id_or_path: str) -> tuple[Session, str]:
        import json

        d = id_or_path if os.path.isfile(os.path.join(id_or_path, "state.json")) else self.session_dir(id_or_path)
        try:
            text = Path(d, "state.json").read_text(encoding="utf-8")
        except OSError as e:
            raise RecipeError(f"no kitchen session '{id_or_path}' in {self.root}") from e
        s = Session.from_json(json.loads(text))
        if s.format != SESSION_FORMAT:
            raise RecipeError(f"session format '{s.format}' is not {SESSION_FORMAT}")
        return s, d

    def save(self, s: Session, d: str) -> None:
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, "state.json.tmp")
        Path(tmp).write_text(jsonfmt.pretty(s.to_json(), sort_keys=False), encoding="utf-8")
        os.replace(tmp, os.path.join(d, "state.json"))


def prepare_ingredients(lr: LoadedRecipe, given: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    for k in sorted(given):
        if lr.ingredient(k) is None:
            known = ", ".join(i.id for i in lr.recipe.ingredients)
            raise RecipeError(f"'{k}' is not an ingredient of {lr.recipe.id} (ingredients: {known})")
    vals: dict[str, Any] = {}
    files: dict[str, Any] = {}
    for ing in lr.recipe.ingredients:
        v = given.get(ing.id)
        if v is None:
            v = ing.default if ing.default is not None else ""
        v = trim(v)
        if not v:
            if ing.required:
                raise RecipeError(f"missing required ingredient '{ing.id}' ({ing.label}). Pass --set {ing.id}=...")
            vals[ing.id] = ""
            continue
        if ing.kind == "number":
            n = utensils.parse_f64(v)
            if n is None:
                raise RecipeError(f"ingredient '{ing.id}' must be a number, got '{v}'")
            if n != n or n in (float("inf"), float("-inf")):
                raise RecipeError(f"ingredient '{ing.id}' must be finite")
        elif ing.kind == "choice":
            if v not in ing.choices:
                from .util import dbg_list

                raise RecipeError(f"ingredient '{ing.id}' must be one of {dbg_list(ing.choices)}, got '{v}'")
        elif ing.kind == "file":
            try:
                h, nbytes = sha256_file(v)
            except RecipeError as e:
                raise RecipeError(f"ingredient '{ing.id}': {e}") from e
            files[ing.id] = {"path": v, "sha256": h, "bytes": nbytes}
        vals[ing.id] = v
    return vals, files


def _context(lr: LoadedRecipe, s: Session) -> dict[str, Any]:
    return {
        "ingredients": s.ingredients,
        "files": s.files,
        "steps": s.outputs,
        "recipe": {"id": lr.recipe.id, "name": lr.recipe.name, "version": lr.recipe.version},
    }


def system_message(lr: LoadedRecipe) -> str:
    s = f'You are carrying out step-by-step instructions from the recipe "{lr.recipe.name}" (id {lr.recipe.id}, version {lr.recipe.version}).'
    if lr.recipe.system is not None:
        s += "\n\n" + trim(lr.recipe.system)
    return s + "\n\n" + FENCE_RULE


def manual_prompt(lr: LoadedRecipe, step_title: str, body: str) -> str:
    return f"{system_message(lr)}\n\n---\n\n## Step: {step_title}\n\n{trim(body)}\n"


def start(kitchen: Kitchen, lr: LoadedRecipe, given: dict[str, str], be: Backend, policy: Policy = DEFAULT) -> tuple[Session, Outcome]:
    errs = recipe_mod.validate(lr, policy)
    if errs:
        raise RecipeError(f"recipe {lr.recipe.id} is not valid:\n  - " + "\n  - ".join(errs))
    ingredients, files = prepare_ingredients(lr, given)
    started = now_utc()
    clock = fixed_clock()
    if clock:
        stamp = parse_rfc3339(clock).astimezone(timezone.utc)  # type: ignore[union-attr]
        digest = sha256_hex(f"{lr.recipe.id}\n{canonical_json(ingredients)}".encode())
        sid = stamp.strftime("%Y%m%d-%H%M%S") + "-" + digest[:6]
    else:
        nonce = sha256_hex(f"{lr.recipe.id}{time.time_ns()}{os.getpid()}".encode())
        sid = time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + nonce[:6]
    if os.path.exists(kitchen.session_dir(sid)):
        raise RecipeError(f"kitchen session {sid} already exists")
    s = Session(
        sid,
        str(Path(lr.dir).resolve()),
        lr.recipe.id,
        lr.recipe.version,
        be.name,
        be.model,
        started,
        None,
        "cooking",
        None,
        ingredients,
        files,
        {},
        [],
    )
    kitchen.save(s, kitchen.session_dir(sid))
    return _run(kitchen, lr, s, be, policy)


def answer(kitchen: Kitchen, session: str, step: str, text: str, be: Backend, policy: Policy = DEFAULT) -> tuple[Session, Outcome]:
    s, d = kitchen.load(session)
    if s.waiting_on != step:
        raise RecipeError(f"session {s.id} is not waiting on step '{step}' (waiting on: {s.waiting_on or 'nothing'})")
    if not trim(text):
        raise RecipeError("the answer is empty")
    os.makedirs(os.path.join(d, "answers"), exist_ok=True)
    Path(d, "answers", f"{step}.md").write_text(text, encoding="utf-8")
    s.outputs[step] = trim(text)
    s.log.append(f"{now_utc()} step {step}: answer pasted in (manual)")
    s.status = "cooking"
    s.waiting_on = None
    kitchen.save(s, d)
    lr = recipe_mod.load(s.recipe_dir)
    return _run(kitchen, lr, s, be, policy)


def resume(kitchen: Kitchen, session: str, be: Backend, policy: Policy = DEFAULT) -> tuple[Session, Outcome]:
    s, _ = kitchen.load(session)
    lr = recipe_mod.load(s.recipe_dir)
    return _run(kitchen, lr, s, be, policy)


def _run(kitchen: Kitchen, lr: LoadedRecipe, s: Session, be: Backend, policy: Policy) -> tuple[Session, Outcome]:
    d = kitchen.session_dir(s.id)
    if lr.recipe.version != s.recipe_version:
        raise RecipeError(f"recipe changed from version {s.recipe_version} to {lr.recipe.version} since this session started")
    for step in lr.recipe.steps:
        kind = {"utensil": 1, "prompt": 2}.get(step.kind, 0)
        action = policy.step_action(kind, 2 if be.kind == "openai" else 1, int(step.id in s.outputs))
        if action == 0:
            continue
        ctx = _context(lr, s)
        if action == 1:
            name = step.utensil or ""
            args = {}
            for k in sorted(step.with_):
                try:
                    args[k] = template.render_plain(step.with_[k], ctx)
                except RecipeError as e:
                    raise RecipeError(f"step '{step.id}': {e}") from e
            try:
                out = utensils.run(name, args, policy)
            except RecipeError as e:
                raise RecipeError(f"step '{step.id}' ({name}): {e}") from e
            s.log.append(f"{now_utc()} step {step.id}: utensil {name} ok")
            s.outputs[step.id] = out
            kitchen.save(s, d)
        elif action in (2, 3):
            body = lr.prompts.get(step.id)
            if body is None:
                raise RecipeError(f"prompt for step '{step.id}' not loaded")
            try:
                rendered = template.render_prompt(body, ctx)
            except RecipeError as e:
                raise RecipeError(f"step '{step.id}': {e}") from e
            if action == 2:
                pdir = os.path.join(d, "prompts")
                os.makedirs(pdir, exist_ok=True)
                pf = os.path.join(pdir, f"{step.id}.md")
                Path(pf).write_text(manual_prompt(lr, step.display_title(), rendered), encoding="utf-8")
                s.status = "waiting"
                s.waiting_on = step.id
                s.log.append(f"{now_utc()} step {step.id}: prompt written for manual paste")
                kitchen.save(s, d)
                return s, Outcome(False, step.id, pf)
            assert be.config is not None
            user = f"## Step: {step.display_title()}\n\n{trim(rendered)}"
            try:
                text = backend_mod.chat(be.config, system_message(lr), user)
            except RecipeError as e:
                raise RecipeError(f"step '{step.id}': {e}") from e
            s.log.append(f"{now_utc()} step {step.id}: answered by {be.name} ({be.config.model})")
            s.outputs[step.id] = trim(text)
            s.backend = be.name
            s.model = be.config.model
            kitchen.save(s, d)
        else:
            raise RecipeError(f"unknown step kind '{step.kind}'")
    s.status = "done"
    s.waiting_on = None
    if s.finished_at is None:
        s.finished_at = now_utc()
    kitchen.save(s, d)
    Path(d, "dish.json").write_text(jsonfmt.pretty(dish(lr, s)), encoding="utf-8")
    return s, Outcome(True)


def dish(lr: LoadedRecipe, s: Session) -> dict[str, Any]:
    steps = []
    for st in lr.recipe.steps:
        m: dict[str, Any] = {"id": st.id, "title": st.display_title(), "kind": st.kind}
        if st.utensil is not None:
            m["utensil"] = st.utensil
        m["output"] = s.outputs.get(st.id)
        steps.append(m)
    return {
        "format": DISH_FORMAT,
        "title": lr.title(),
        "recipe": {"id": lr.recipe.id, "name": lr.recipe.name, "version": lr.recipe.version},
        "session": s.id,
        "status": s.status,
        "started_at": s.started_at,
        "finished_at": s.finished_at,
        "backend": s.backend,
        "model": s.model,
        "ingredients": s.ingredients,
        "files": s.files,
        "steps": steps,
        "made_with": TOOL_VERSION,
    }
