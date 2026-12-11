# SPDX-License-Identifier: Apache-2.0
"""The scripts of a project: the files in its scripts folder, listed with what each does, and run one."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from .. import runner
from ..errors import ConfigError, UsageError
from . import running

_SKIP = ("__pycache__",)


@dataclass(frozen=True)
class Planned:
    """One script run: the file, the command line, the folder it runs in, the number of arguments given."""

    path: Path
    step: list
    cwd: Path
    arguments: int


def folder(ctx):
    """The folder of the scripts: the path scripts of the project (also from the profile or --path), or --path
    scripts=DIR without a project."""
    if ctx.project is not None and "scripts" in ctx.project.paths:
        found = ctx.project.paths["scripts"]
    elif ctx.flag_paths and "scripts" in ctx.flag_paths:
        found = (ctx.cwd / Path(ctx.flag_paths["scripts"]).expanduser()).resolve()
    else:
        raise ConfigError("no scripts folder: scripts in [paths] of the project or the profile, "
                          "or --path scripts=DIR")
    if not found.is_dir():
        raise ConfigError(f"the scripts folder {found} is not a folder")
    return found


def _scripts(where):
    return sorted(p for p in where.iterdir()
                  if p.is_file() and not p.name.startswith(".") and p.name not in _SKIP and p.suffix != ".pyc")


def describe(path):
    """The first line that says what a script does: a comment after #! and SPDX, or a Python docstring."""
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            lines = [next(f, "") for _ in range(30)]
    except OSError:
        return ""
    for text in (line.strip() for line in lines):
        if not text or text.startswith("#!") or "SPDX-License-Identifier" in text:
            continue
        for quote in ('"""', "'''"):
            if text.startswith(quote):
                return text[3:].split(quote)[0].strip()
        if text.startswith("#"):
            text = text.lstrip("#").strip()
            if text:
                return text
            continue
        return ""
    return ""


def list_all(ctx):
    """(rows: name and what each does, the folder)."""
    where = folder(ctx)
    return [{"name": p.name, "help": describe(p)} for p in _scripts(where)], where


def lines(rows):
    """The rows of list_all as lines to read (the command line and the TUI)."""
    width = max((len(r["name"]) for r in rows), default=0)
    return [f"{r['name']:<{width}}  {r['help']}".rstrip() for r in rows]


def _find(where, name):
    if not name or "/" in name or name in (".", ".."):
        raise UsageError(f"'{name}': give the name of a script in {where} (see: familiar script list)")
    path = where / name
    if path.is_file():
        return path
    found = [p for p in _scripts(where) if p.stem == name]
    if len(found) == 1:
        return found[0]
    if found:
        raise UsageError(f"several scripts are named '{name}': {', '.join(p.name for p in found)}; give the whole name")
    raise UsageError(f"no script '{name}' in {where}; see: familiar script list")


def _command_for(path):
    if os.access(path, os.X_OK):
        return [str(path)]
    if path.suffix == ".py":
        return [sys.executable, str(path)]
    if path.suffix == ".sh":
        return ["bash", str(path)]
    raise UsageError(f"{path.name} is not executable: chmod +x it, or name it .py or .sh")


def plan(ctx, name, extra=None):
    """What running the script NAME with the arguments extra would run (nothing runs yet)."""
    path = _find(folder(ctx), name)
    extra = list(extra or [])
    cwd = ctx.project.workdir if ctx.project is not None else ctx.cwd
    return Planned(path, _command_for(path) + extra, cwd, len(extra))


def run(ctx, planned, save=None, duration=None, duration_text=None):
    """Run a planned script; save: the file of --save ("" for a new one, None without); the runner.Result."""
    save_file = running.open_save(ctx, ("script", planned.path.stem), save, duration, False)
    ctx.log.info("script: %s (%d argument%s)", planned.path.name, planned.arguments,
                 "" if planned.arguments == 1 else "s")
    ctx.log.debug("script path: %s", planned.path)
    try:
        result = runner.run([planned.step], planned.cwd, save=save_file, duration=duration, out=ctx.ui.output,
                            stop=ctx.ui.stop, direct=ctx.ui.direct)
    finally:
        if save_file is not None:
            save_file.close()
    running.finish(ctx, "script", planned.path.name, result, 1, duration_text)
    return result
