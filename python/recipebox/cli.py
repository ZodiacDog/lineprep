# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""recipe-py: the Recipe Box command line, Python edition (same commands and output as the Rust 'recipe')."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from . import RecipeError, __version__, bundle, cook, export, jsonfmt, ledger, plate, recipe, utensils
from . import policy as policy_mod
from .backend import MANUAL, Backend, OpenAiConfig
from .policy import DEFAULT, Policy

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


def _backend(name: str) -> Backend:
    if name == "manual":
        return MANUAL
    if name in ("openai", "openai-compatible"):
        return Backend("openai", OpenAiConfig.from_env())
    raise RecipeError(f"unknown backend '{name}' (manual, openai)")


def _report(kitchen: cook.Kitchen, s: cook.Session, o: cook.Outcome) -> None:
    if o.done:
        print(f"Cooked: session {s.id} is done ({len(s.outputs)} steps).")
        print(f"Dish: {os.path.join(kitchen.session_dir(s.id), 'dish.json')}")
        print(f"Serve it with: recipe plate {s.id} --to <folder> [--format markdown|json|csv|all]")
    else:
        print(f"Waiting for an AI answer on step '{o.step}' (session {s.id}).")
        print(f"1. Open {o.prompt_file} and paste it into any AI chat.")
        print("2. Save the AI's reply to a file, then run:")
        print(f"   recipe answer {s.id} --step {o.step} --file <reply.md>")
    for sid in sorted(s.outputs):
        out = s.outputs[sid]
        if isinstance(out, dict):
            if isinstance(out.get("head"), str) and "entry" in out:
                print(f"Ledger head after step '{sid}': {out['head']}  (write this down somewhere the ledger's writer can't change)")
            if out.get("ok") is False:
                print(f"WARNING: step '{sid}' reports problems: {jsonfmt.compact(out.get('problems'))}")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--cookbooks", default=argparse.SUPPRESS, help="folder holding cookbooks (default: $RECIPE_PATH or ./cookbooks)")
    common.add_argument("--kitchen", default=argparse.SUPPRESS, help="kitchen folder for sessions (default: $RECIPE_KITCHEN or ./kitchen)")
    p = argparse.ArgumentParser(
        prog="recipe-py", parents=[common], description="Recipe Box: portable prompt recipes with vetted exact tools, for any AI."
    )
    p.add_argument("--version", action="version", version=f"recipe-py {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name: str, help: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, parents=[common], help=help)

    add("list", "List recipes in the cookbooks folder")
    a = add("show", "Show a recipe's ingredients and steps")
    a.add_argument("recipe")
    a = add("validate", "Validate one recipe, or all of them")
    a.add_argument("recipe", nargs="?")
    a.add_argument("--all", action="store_true")
    add("utensils", "List the built-in utensils")
    a = add("cook", "Cook a recipe")
    a.add_argument("recipe")
    a.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    a.add_argument("--ingredients")
    a.add_argument("--backend", default="manual")
    a = add("answer", "Paste an AI's answer for the step a session is waiting on, then keep cooking")
    a.add_argument("session")
    a.add_argument("--step", required=True)
    a.add_argument("--file")
    a.add_argument("--backend", default="manual")
    a = add("resume", "Continue a session")
    a.add_argument("session")
    a.add_argument("--backend", default="manual")
    a = add("plate", "Serve a finished dish to a folder")
    a.add_argument("session")
    a.add_argument("--to", required=True)
    a.add_argument("--format")
    a.add_argument("--force", action="store_true")
    a = add("pack", "Pack a recipe (and optionally a dish) into one shareable .recipebox file")
    a.add_argument("recipe")
    a.add_argument("--out", required=True)
    a.add_argument("--dish")
    a.add_argument("--include", action="append", default=[])
    a = add("unpack", "Verify and unpack a .recipebox file")
    a.add_argument("bundle")
    a.add_argument("--to", required=True)
    a.add_argument("--expect")
    a.add_argument("--force", action="store_true")
    a = add("export", "Export a recipe for another AI system: skill (SKILL.md), prompt, cursor")
    a.add_argument("recipe")
    a.add_argument("--to", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--force", action="store_true")
    a = add("utensil", "Run one built-in utensil directly and print its result as JSON")
    a.add_argument("name")
    a.add_argument("--arg", action="append", default=[], metavar="KEY=VALUE")
    add("policy-table", argparse.SUPPRESS)
    a = add("ledger", "Work with a find ledger directly")
    lsub = a.add_subparsers(dest="op", required=True)
    b = lsub.add_parser("verify")
    b.add_argument("ledger")
    b.add_argument("--photos-root")
    b = lsub.add_parser("show")
    b.add_argument("ledger")
    b = lsub.add_parser("csv")
    b.add_argument("ledger")
    return p


def run(argv: list[str] | None = None, policy: Policy = DEFAULT) -> int:
    args = build_parser().parse_args(argv)
    books = getattr(args, "cookbooks", None) or os.environ.get("RECIPE_PATH") or "cookbooks"
    kitchen = cook.Kitchen(getattr(args, "kitchen", None) or os.environ.get("RECIPE_KITCHEN") or "kitchen")
    c = args.cmd
    if c == "list":
        dirs = recipe.discover(books)
        if not dirs:
            print(f"No recipes under {books}")
        for d in dirs:
            try:
                lr = recipe.load(d)
                print(f"{lr.recipe.id:<34} v{lr.recipe.version:<7} {lr.recipe.kind:<10} {lr.recipe.name}")
            except RecipeError as e:
                print(f"{str(d):<34} (cannot load: {e})")
    elif c == "show":
        lr = recipe.resolve(args.recipe, books)
        x = lr.recipe
        print(f"{x.id} — {x.name} (v{x.version}, {x.kind})\n{x.summary}\n")
        print(f"Authors: {'; '.join(x.authors)}")
        print("\nIngredients:")
        for i in x.ingredients:
            dflt = f" [default: {i.default}]" if i.default is not None else ""
            print(f"  {i.id:<14} {i.kind:<7} {'' if i.required else '(optional) '}{i.label}{dflt}")
        print("\nSteps:")
        for n, s in enumerate(x.steps):
            what = f"utensil {s.utensil}" if s.utensil is not None else f"prompt {s.prompt or ''}"
            print(f"  {n + 1}. {s.id:<14} {s.display_title():<40} {what}")
    elif c == "validate":
        if args.recipe and not args.all:
            dirs = [recipe.resolve(args.recipe, books).dir]
        elif args.all and not args.recipe:
            dirs = recipe.discover(books)
        else:
            raise RecipeError("give a recipe or --all")
        bad = 0
        for d in dirs:
            try:
                lr = recipe.load(d)
            except RecipeError as e:
                bad += 1
                print(f"FAIL {d}: {e}")
                continue
            errs = recipe.validate(lr, policy)
            if not errs:
                print(f"OK   {lr.recipe.id}")
            else:
                bad += 1
                print(f"FAIL {lr.recipe.id}")
                for e in errs:
                    print(f"     - {e}")
        print(f"{len(dirs)} recipe(s), {len(dirs) - bad} valid, {bad} invalid")
        if bad:
            return 1
    elif c == "utensils":
        print("Built-in utensils (the only code a recipe can run):")
        for u in utensils.CATALOG:
            print(f"\n{u.name}\n  {u.summary}")
            for a in u.args:
                print(f"    {a.name:<18} {'required' if a.required else 'optional'} {a.help}")
    elif c == "cook":
        lr = recipe.resolve(args.recipe, books)
        given: dict[str, str] = {}
        if args.ingredients:
            try:
                with open(args.ingredients, "rb") as f:
                    t: dict[str, Any] = tomllib.load(f)
            except (OSError, tomllib.TOMLDecodeError) as e:
                raise RecipeError(f"{args.ingredients} is not valid TOML: {e}") from e
            for k, v in t.items():
                given[k] = (
                    v
                    if isinstance(v, str)
                    else ("true" if v is True else "false" if v is False else jsonfmt.fmt_float(v) if isinstance(v, float) else str(v))
                )
        for kv in args.set:
            if "=" not in kv:
                raise RecipeError(f"--set needs KEY=VALUE, got '{kv}'")
            k, v = kv.split("=", 1)
            given[k.strip()] = v
        s, o = cook.start(kitchen, lr, given, _backend(args.backend), policy)
        _report(kitchen, s, o)
    elif c == "answer":
        if args.file:
            try:
                with open(args.file, encoding="utf-8") as f:
                    text = f.read()
            except OSError as e:
                raise RecipeError(f"cannot read {args.file}: {e.strerror or e}") from e
        else:
            text = sys.stdin.read()
        s, o = cook.answer(kitchen, args.session, args.step, text, _backend(args.backend), policy)
        _report(kitchen, s, o)
    elif c == "resume":
        s, o = cook.resume(kitchen, args.session, _backend(args.backend), policy)
        _report(kitchen, s, o)
    elif c == "plate":
        s, _ = kitchen.load(args.session)
        if s.status != "done":
            raise RecipeError(f"session {s.id} is not finished yet (status: {s.status})")
        lr = recipe.load(s.recipe_dir)
        dish = cook.dish(lr, s)
        fmt = args.format or lr.recipe.plating.default or "markdown"
        for f in ["markdown", "json", "csv"] if fmt == "all" else [fmt]:
            print(f"Served {plate.serve(dish, args.to, f, args.force)}")
    elif c == "pack":
        lr = recipe.resolve(args.recipe, books)
        errs = recipe.validate(lr, policy)
        if errs:
            raise RecipeError("refusing to pack an invalid recipe:\n  - " + "\n  - ".join(errs))
        dish_v = None
        if args.dish:
            s, _ = kitchen.load(args.dish)
            if s.recipe_id != lr.recipe.id:
                raise RecipeError(f"session {s.id} cooked {s.recipe_id}, not {lr.recipe.id}")
            if s.status != "done":
                raise RecipeError(f"session {s.id} is not finished")
            d = cook.dish(lr, s)
            dish_v = (d, plate.to_markdown(d))
        m, h = bundle.pack(lr, args.out, dish_v, args.include)
        print(f"Packed {args.out} ({len(m['files'])} files, dish included: {'true' if m['includes_dish'] else 'false'})")
        print(f"Manifest SHA-256: {h}")
        print(f"Tell the receiver this hash; they can check it with: recipe unpack {args.out} --to <folder> --expect {h}")
    elif c == "unpack":
        rep = bundle.unpack(args.bundle, args.to, args.expect, args.force, policy)
        m = rep.manifest
        print(f"Verified {len(m['files'])} files against the manifest (SHA-256 {rep.manifest_sha256}).")
        print(
            f'Recipe {m["recipe_id"]} v{m["recipe_version"]} "{m["recipe_name"]}"; dish included: {"true" if m["includes_dish"] else "false"}'
        )
        print(f"Unpacked to {args.to}")
        if args.expect is None:
            print("Tip: ask the sender for the manifest hash and pass --expect to be sure it's the bundle they sent.")
    elif c == "export":
        lr = recipe.resolve(args.recipe, books)
        print(f"Exported {export.export(lr, args.to, args.out, args.force)}")
    elif c == "utensil":
        m2: dict[str, str] = {}
        for kv in args.arg:
            if "=" not in kv:
                raise RecipeError(f"--arg needs KEY=VALUE, got '{kv}'")
            k, v = kv.split("=", 1)
            m2[k.strip()] = v
        print(jsonfmt.pretty(utensils.run(args.name, m2, policy)))
    elif c == "policy-table":
        for row in policy_mod.table(policy):
            print(row)
    elif c == "ledger":
        if args.op == "verify":
            r = ledger.verify(args.ledger, args.photos_root, policy)
            if r.ok:
                print(f"OK: {r.entries} entries, chain intact; {r.photos_checked} photo(s) re-checked.")
            else:
                print(f"TAMPERED: {len(r.problems)} problem(s) in {r.entries} entries:")
                for pr in r.problems:
                    print(f"  - {pr}")
            if r.ok:
                print(f"Head: {r.head}")
            else:
                print(f"Last trusted head (before the first problem): {r.head}")
            print(f"Note: {r.note}")
            if not r.ok:
                return 1
        elif args.op == "show":
            for e in ledger.entries(args.ledger):
                print(jsonfmt.pretty(e))
        else:
            sys.stdout.write(plate.ledger_csv(ledger.entries(args.ledger)))
    return 0


def main(argv: list[str] | None = None, policy: Policy = DEFAULT) -> None:
    try:
        code = run(argv, policy)
    except RecipeError as e:
        print(f"error: {e}", file=sys.stderr)
        code = 2
    sys.stdout.flush()
    sys.exit(code)
