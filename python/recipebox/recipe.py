# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""The recipebox/1 recipe format: loading and validation (same rules and messages as the Rust edition)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

from . import RecipeError, utensils
from .policy import DEFAULT, Policy
from .template import find_refs
from .util import dbg_list

FORMAT = "recipebox/1"
KINDS = ("shortcut", "procedure", "program")
INGREDIENT_KINDS = ("text", "number", "file", "choice")
PLATE_FORMATS = ("markdown", "json", "csv")


@dataclass
class Ingredient:
    id: str
    kind: str
    label: str
    required: bool = True
    unit: str | None = None
    default: str | None = None
    choices: list[str] = field(default_factory=list)
    help: str | None = None


@dataclass
class Step:
    id: str
    kind: str
    title: str | None = None
    utensil: str | None = None
    with_: dict[str, str] = field(default_factory=dict)
    prompt: str | None = None

    def display_title(self) -> str:
        return self.title if self.title is not None else self.id.replace("_", " ").replace("-", " ")


@dataclass
class Plating:
    title: str | None = None
    formats: list[str] = field(default_factory=list)
    default: str | None = None


@dataclass
class Recipe:
    format: str
    id: str
    name: str
    version: str
    kind: str
    summary: str
    steps: list[Step]
    authors: list[str] = field(default_factory=list)
    license: str | None = None
    tags: list[str] = field(default_factory=list)
    system: str | None = None
    ingredients: list[Ingredient] = field(default_factory=list)
    plating: Plating = field(default_factory=Plating)


@dataclass
class LoadedRecipe:
    dir: Path
    recipe: Recipe
    prompts: dict[str, str]
    load_problems: list[str]

    def ingredient(self, iid: str) -> Ingredient | None:
        return next((i for i in self.recipe.ingredients if i.id == iid), None)

    def title(self) -> str:
        return self.recipe.plating.title if self.recipe.plating.title is not None else self.recipe.name


# ---- strict schema (the Rust edition uses serde with deny_unknown_fields) ----


def _expect(d: Any, where: str, spec: dict[str, tuple[type, bool]]) -> dict[str, Any]:
    if not isinstance(d, dict):
        raise RecipeError(f"{where} must be a table")
    for k in d:
        if k not in spec:
            raise RecipeError(f"{where}: unknown field '{k}'")
    out = {}
    for k, (typ, required) in spec.items():
        if k not in d:
            if required:
                raise RecipeError(f"{where}: missing field '{k}'")
            continue
        v = d[k]
        if typ is list:
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise RecipeError(f"{where}: '{k}' must be a list of strings")
        elif typ is dict:
            if not isinstance(v, dict) or not all(isinstance(x, str) for x in v.values()):
                raise RecipeError(f"{where}: '{k}' must be a table of strings")
        elif typ is bool:
            if not isinstance(v, bool):
                raise RecipeError(f"{where}: '{k}' must be true or false")
        elif not isinstance(v, typ):
            raise RecipeError(f"{where}: '{k}' must be a string")
        out[k] = v
    return out


def _parse(data: dict[str, Any]) -> Recipe:
    top = _expect(
        data,
        "recipe",
        {
            "format": (str, True),
            "id": (str, True),
            "name": (str, True),
            "version": (str, True),
            "kind": (str, True),
            "summary": (str, True),
            "authors": (list, False),
            "license": (str, False),
            "tags": (list, False),
            "system": (str, False),
            "ingredients": (object, False),
            "steps": (object, True),
            "plating": (object, False),
        },
    )
    ings = []
    raw_ings = top.get("ingredients", [])
    if not isinstance(raw_ings, list):
        raise RecipeError("recipe: 'ingredients' must be an array of tables")
    for n, i in enumerate(raw_ings):
        d = _expect(
            i,
            f"ingredients[{n}]",
            {
                "id": (str, True),
                "kind": (str, True),
                "label": (str, True),
                "required": (bool, False),
                "unit": (str, False),
                "default": (str, False),
                "choices": (list, False),
                "help": (str, False),
            },
        )
        ings.append(
            Ingredient(
                d["id"],
                d["kind"],
                d["label"],
                d.get("required", True),
                d.get("unit"),
                d.get("default"),
                list(d.get("choices", [])),
                d.get("help"),
            )
        )
    steps = []
    if not isinstance(top["steps"], list):
        raise RecipeError("recipe: 'steps' must be an array of tables")
    for n, s in enumerate(top["steps"]):
        d = _expect(
            s,
            f"steps[{n}]",
            {
                "id": (str, True),
                "kind": (str, True),
                "title": (str, False),
                "utensil": (str, False),
                "with": (dict, False),
                "prompt": (str, False),
            },
        )
        steps.append(Step(d["id"], d["kind"], d.get("title"), d.get("utensil"), dict(d.get("with", {})), d.get("prompt")))
    pl = Plating()
    if "plating" in top:
        d = _expect(top["plating"], "plating", {"title": (str, False), "formats": (list, False), "default": (str, False)})
        pl = Plating(d.get("title"), list(d.get("formats", [])), d.get("default"))
    return Recipe(
        top["format"],
        top["id"],
        top["name"],
        top["version"],
        top["kind"],
        top["summary"],
        steps,
        list(top.get("authors", [])),
        top.get("license"),
        list(top.get("tags", [])),
        top.get("system"),
        ings,
        pl,
    )


def safe_relative(p: str) -> bool:
    if not p or "\\" in p or p.startswith("/"):
        return False
    return all(part not in ("..",) for part in PurePosixPath(p).parts)


def load(d: str | os.PathLike[str]) -> LoadedRecipe:
    dirp = Path(d)
    manifest = dirp / "recipe.toml"
    try:
        text = manifest.read_text(encoding="utf-8")
    except OSError as e:
        raise RecipeError(f"cannot read {manifest}: {e.strerror or e}") from e
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise RecipeError(f"{manifest} is not a valid recipe: {e}") from e
    try:
        recipe = _parse(data)
    except RecipeError as e:
        raise RecipeError(f"{manifest} is not a valid recipe: {e}") from e
    prompts: dict[str, str] = {}
    problems: list[str] = []
    for s in recipe.steps:
        if s.prompt is not None:
            if not safe_relative(s.prompt):
                problems.append(f"step '{s.id}': prompt path '{s.prompt}' must be a relative path inside the recipe folder")
                continue
            try:
                prompts[s.id] = (dirp / s.prompt).read_text(encoding="utf-8")
            except OSError as e:
                problems.append(f"step '{s.id}': cannot read prompt '{s.prompt}': {e.strerror or e}")
    return LoadedRecipe(dirp, recipe, prompts, problems)


def _valid_id(i: str) -> bool:
    if not i:
        return False
    for seg in i.split("."):
        if not seg or seg.startswith("-") or seg.endswith("-"):
            return False
        if not all(c.isascii() and (c.islower() or c.isdigit() or c in "-_") for c in seg):
            return False
    return True


def _valid_key(i: str) -> bool:
    return bool(i) and all(c.isascii() and (c.islower() or c.isdigit() or c == "_") for c in i)


def _valid_semver(v: str) -> bool:
    core = v.replace("+", "-").split("-")[0]
    parts = core.split(".")
    return len(parts) == 3 and all(p and p.isascii() and p.isdigit() for p in parts)


def validate(lr: LoadedRecipe, policy: Policy = DEFAULT) -> list[str]:
    r = lr.recipe
    errs = list(lr.load_problems)
    if r.format != FORMAT:
        errs.append(f"format is '{r.format}', this reader understands '{FORMAT}'")
    if not _valid_id(r.id):
        errs.append(f"id '{r.id}' must be dotted lowercase segments (a-z, 0-9, -, _)")
    if not _valid_semver(r.version):
        errs.append(f"version '{r.version}' must look like 1.2.3")
    if r.kind not in KINDS:
        errs.append(f"kind '{r.kind}' must be one of {dbg_list(KINDS)}")
    if not r.name.strip() or not r.summary.strip():
        errs.append("name and summary must not be empty")

    ing_ids: set[str] = set()
    file_ids: set[str] = set()
    for i in r.ingredients:
        if not _valid_key(i.id):
            errs.append(f"ingredient id '{i.id}' must be lowercase a-z, 0-9, _")
        if i.id in ing_ids:
            errs.append(f"duplicate ingredient id '{i.id}'")
        ing_ids.add(i.id)
        if i.kind not in INGREDIENT_KINDS:
            errs.append(f"ingredient '{i.id}': kind '{i.kind}' must be one of {dbg_list(INGREDIENT_KINDS)}")
        if i.kind == "file":
            file_ids.add(i.id)
        if i.kind == "choice":
            if not i.choices:
                errs.append(f"ingredient '{i.id}': choice needs a non-empty choices list")
            if i.default is not None and i.default not in i.choices:
                errs.append(f"ingredient '{i.id}': default '{i.default}' is not one of its choices")
        if i.kind == "number" and i.default is not None and not _rust_parses_f64(i.default):
            errs.append(f"ingredient '{i.id}': default '{i.default}' is not a number")

    if not r.steps:
        errs.append("a recipe needs at least one step")
    earlier: dict[str, str] = {}
    for s in r.steps:
        if not _valid_key(s.id):
            errs.append(f"step id '{s.id}' must be lowercase a-z, 0-9, _")
        if s.id in earlier:
            errs.append(f"duplicate step id '{s.id}'")
        if s.kind == "utensil":
            if s.prompt is not None:
                errs.append(f"step '{s.id}': a utensil step cannot also have a prompt")
            if s.utensil is None:
                errs.append(f"step '{s.id}': utensil step needs 'utensil'")
            else:
                spec = utensils.spec(s.utensil)
                if spec is None:
                    errs.append(
                        f"step '{s.id}': unknown utensil '{s.utensil}' (only the built-in vetted set can run; see 'recipe utensils')"
                    )
                else:
                    for a in spec.args:
                        if a.required and a.name not in s.with_:
                            errs.append(f"step '{s.id}': utensil '{spec.name}' needs argument '{a.name}'")
                    for k in sorted(s.with_):
                        if not any(a.name == k for a in spec.args):
                            errs.append(f"step '{s.id}': utensil '{spec.name}' has no argument '{k}'")
            for k in sorted(s.with_):
                _check_refs(errs, f"step '{s.id}' argument '{k}'", s.with_[k], ing_ids, file_ids, earlier, True, policy)
        elif s.kind == "prompt":
            if s.utensil is not None or s.with_:
                errs.append(f"step '{s.id}': a prompt step cannot have 'utensil' or 'with'")
            if s.prompt is None:
                errs.append(f"step '{s.id}': prompt step needs 'prompt' (a Markdown file)")
            body = lr.prompts.get(s.id)
            if body is not None:
                _check_refs(errs, f"step '{s.id}' prompt", body, ing_ids, file_ids, earlier, False, policy)
        else:
            errs.append(f"step '{s.id}': kind '{s.kind}' must be 'utensil' or 'prompt'")
        earlier[s.id] = s.kind

    for f in r.plating.formats:
        if f not in PLATE_FORMATS:
            errs.append(f"plating format '{f}' must be one of {dbg_list(PLATE_FORMATS)}")
    if r.plating.default is not None and r.plating.default not in PLATE_FORMATS:
        errs.append(f"plating default '{r.plating.default}' must be one of {dbg_list(PLATE_FORMATS)}")
    return errs


def _rust_parses_f64(s: str) -> bool:
    """Rust's str::parse::<f64> (no surrounding spaces, no underscores; inf/nan words allowed)."""
    if s != s.strip() or "_" in s or not s:
        return False
    try:
        float(s)
    except ValueError:
        return False
    return True


def _check_refs(
    errs: list[str], whr: str, text: str, ings: set[str], files: set[str], earlier: dict[str, str], utensil_arg: bool, policy: Policy
) -> None:
    try:
        refs = find_refs(text)
    except RecipeError as e:
        errs.append(f"{whr}: {e}")
        return
    for rf in refs:
        name = ".".join(rf.path)
        second = rf.path[1] if len(rf.path) > 1 else ""
        h = rf.path[0]
        if h == "ingredients":
            head, shape = 1, len(rf.path) == 2 and second in ings
        elif h == "files":
            head, shape = 2, len(rf.path) == 3 and second in files and rf.path[2] in ("sha256", "bytes", "path")
        elif h == "steps":
            head, shape = 3, True
        elif h == "recipe":
            head, shape = 4, len(rf.path) == 2 and second in ("id", "name", "version")
        else:
            head, shape = 0, False
        target = 0
        if head == 3 and second in earlier:
            target = 2 if earlier[second] == "prompt" else 1
        code = policy.ref_check(head, int(shape), 1 if utensil_arg else 2, target)
        ref = "{{" + name + "}}"
        msgs = {
            1: f"{whr}: {ref} is not a declared ingredient",
            2: f"{whr}: {ref} must be files.<file ingredient>.sha256|bytes|path",
            3: f"{whr}: {ref} must refer to an earlier step",
            4: f"{whr}: {ref} feeds AI output into a utensil; utensil arguments may only use ingredients and earlier utensil results",
            5: f"{whr}: {ref} must be recipe.id|name|version",
        }
        if code != 0:
            errs.append(msgs.get(code, f"{whr}: {ref} must start with ingredients., files., steps. or recipe."))


def discover(root: str | os.PathLike[str]) -> list[Path]:
    out: list[Path] = []

    def walk(d: Path, depth: int) -> None:
        if (d / "recipe.toml").is_file():
            out.append(d)
            return
        if depth == 0:
            return
        try:
            kids = sorted((p for p in d.iterdir() if p.is_dir()), key=lambda p: os.fsencode(p.name))
        except OSError:
            return
        for k in kids:
            walk(k, depth - 1)

    walk(Path(root), 3)
    return out


def resolve(arg: str, cookbooks: str | os.PathLike[str]) -> LoadedRecipe:
    p = Path(arg)
    if (p / "recipe.toml").is_file():
        return load(p)
    for d in discover(cookbooks):
        try:
            lr = load(d)
        except RecipeError:
            continue
        if lr.recipe.id == arg:
            return lr
    raise RecipeError(f"no recipe '{arg}' (not a folder with recipe.toml, and no id match under {cookbooks})")
