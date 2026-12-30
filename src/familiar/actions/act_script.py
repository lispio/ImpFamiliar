# SPDX-License-Identifier: Apache-2.0
"""The scripts of a project: the files in its scripts folders (the paths scripts and scripts_*), listed with what
each does, and run one; the ones run last are kept for the TUI."""

import inspect
import itertools
import json
import os
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

from ..common import paths, runner
from ..common.errors import ConfigError, UsageError
from . import act_running

ABOUT_LINES = 200  # how far from the start of a script its description may go
RECENT_KEPT = 20  # files remembered: more than are shown, as some may be of another project or gone


@dataclass(frozen=True)
class Planned:
    """One script run: the file, the command line, the folder it runs in, the number of arguments given."""

    path: Path
    step: list
    cwd: Path
    arguments: int


@dataclass(frozen=True)
class Folder:
    """A folder of scripts: the name of its path ("scripts", "scripts_sd"), its title (what the user sees and gives:
    the name of the folder, with the one above it when two have the same), where it is."""

    path_name: str
    title: str
    where: Path


def is_scripts(path_name):
    """A path of [paths] that holds scripts: scripts, scripts_sd, ..."""
    return path_name == "scripts" or path_name.startswith("scripts_")


def _titles(found):
    """{name of the path: title} for {name of the path: folder}: short, but never the same twice."""
    for title in (lambda name: found[name].name, lambda name: "/".join(found[name].parts[-2:]), lambda name: name):
        titles = {name: title(name) for name in found}
        if len(set(titles.values())) == len(titles):
            return titles
    return titles


def folders(ctx):
    """Every Folder of scripts, also one that does not exist: the path scripts, then scripts_* by name, of the
    project (also from the profile or --path), or only --path without a project. The same folder once."""
    if ctx.project is not None:
        paths_now = ctx.project.paths
    else:
        paths_now = {name: (ctx.cwd / Path(given).expanduser()).resolve()
                     for name, given in (ctx.flag_paths or {}).items()}
    found = {}
    for name in sorted(filter(is_scripts, paths_now)):  # "scripts" comes first by itself
        if paths_now[name] not in found.values():
            found[name] = paths_now[name]
    if not found:
        raise ConfigError("no scripts folder: scripts in [paths] of the project or the profile, "
                          "or --path scripts=DIR")
    titles = _titles(found)
    return [Folder(name, titles[name], where) for name, where in found.items()]


def _existing(ctx):
    """The folders that exist; an error when there is none."""
    every = folders(ctx)
    found = [f for f in every if f.where.is_dir()]
    if not found:
        raise ConfigError(f"the scripts folder {every[0].where} is not a folder")
    return found


def _scripts(where):
    return sorted(p for p in where.iterdir()
                  if p.is_file() and not p.name.startswith(".") and p.suffix != ".pyc")


def about(path):
    """What a script says of itself at its start, its lines as written: the first block of comments after #! and
    SPDX (to an empty line or the code), or a Python docstring; "" without one."""
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            lines = [line.rstrip() for line in itertools.islice(f, ABOUT_LINES)]
    except OSError:
        return ""
    found = []
    for number, line in enumerate(lines):
        text = line.strip()
        if not found and (not text.strip("#") or text.startswith("#!") or "SPDX-License-Identifier" in text):
            continue  # before the description: empty lines, #!, the license
        if not found and text[:3] in ('"""', "'''"):
            rest = "\n".join([text[3:]] + lines[number + 1:])
            return inspect.cleandoc(rest.split(text[:3])[0])
        if not text.startswith("#"):
            break
        found.append(text[1:])
    return textwrap.dedent("\n".join(found)).strip()


def describe(path):
    """The first line of what a script says of itself."""
    return about(path).partition("\n")[0].strip()


def rows_of(folder):
    """The scripts of a Folder: name, what each does (help), the title of the folder, the file (path)."""
    return [{"name": p.name, "help": describe(p), "folder": folder.title, "path": str(p)}
            for p in _scripts(folder.where)]


def list_all(ctx):
    """(the rows of every folder that exists, where they are, as text)."""
    found = _existing(ctx)
    return [row for folder in found for row in rows_of(folder)], ", ".join(str(f.where) for f in found)


def lines(rows):
    """The rows of list_all as lines to read (the command line and the TUI)."""
    width = max((len(r["name"]) for r in rows), default=0)
    return [f"{r['name']:<{width}}  {r['help']}".rstrip() for r in rows]


def _find(found, name):
    """The file of the script NAME, or FOLDER/NAME, in the folders found. The whole file name goes before the name
    without its suffix."""
    in_folder, _, file_name = name.rpartition("/")
    chosen = [f for f in found if in_folder in ("", f.title, f.path_name)]
    if not chosen or file_name in ("", ".", ".."):
        raise UsageError(f"'{name}': give the name of a script in {', '.join(str(f.where) for f in found)} "
                         "(see: familiar script list)")
    matches = [(f, f.where / file_name) for f in chosen if (f.where / file_name).is_file()]
    matches = matches or [(f, p) for f in chosen for p in _scripts(f.where) if p.stem == file_name]
    if len(matches) == 1:
        return matches[0][1]
    if not matches:
        raise UsageError(f"no script '{name}' in {', '.join(str(f.where) for f in chosen)}; see: familiar script list")
    if len({f.title for f, _ in matches}) == 1:
        shown = [p.name for _, p in matches]
    else:
        shown = [f"{f.title}/{p.name}" for f, p in matches]
    raise UsageError(f"several scripts are named '{name}': {', '.join(shown)}; give the whole name")


def _command_for(path):
    if os.access(path, os.X_OK):
        return [str(path)]
    if path.suffix == ".py":
        return [sys.executable, str(path)]
    if path.suffix == ".sh":
        return ["bash", str(path)]
    raise UsageError(f"{path.name} is not executable: chmod +x it, or name it .py or .sh")


def _recent_file(profile):
    return paths.state_dir() / f"recent-scripts-{profile}.json"


def recent(ctx):
    """The files of the scripts run last in this profile, the newest first (some may be gone)."""
    try:
        found = json.loads(_recent_file(ctx.profile).read_text(encoding="utf-8"))["scripts"]
        return [path for path in found if isinstance(path, str)]
    except (OSError, ValueError, KeyError, TypeError):  # none yet, or not readable: only a help, never an error
        return []


def _remember(ctx, path):
    found = [str(path)] + [p for p in recent(ctx) if p != str(path)]
    try:
        paths.write_private(_recent_file(ctx.profile),
                            json.dumps({"schema": 1, "scripts": found[:RECENT_KEPT]}, indent=2) + "\n")
    except OSError as e:
        ctx.log.warning("the scripts run last cannot be kept (%s)", e.strerror)


def plan(ctx, name, extra=None):
    """What running the script NAME (or FOLDER/NAME) with the arguments extra would run (nothing runs yet)."""
    path = _find(_existing(ctx), name)
    extra = list(extra or [])
    cwd = ctx.project.workdir if ctx.project is not None else ctx.cwd
    return Planned(path, _command_for(path) + extra, cwd, len(extra))


def run(ctx, planned, save=None, duration=None, duration_text=None, log=None):
    """Run a planned script; save: the file of --save ("" for a new one, None without); log: the log of the step of
    a pipeline, open, which gets the output too. The runner.Result."""
    save_file = act_running.open_save(ctx, ("script", planned.path.stem), save, duration, False)
    ctx.log.info("script: %s (%d argument%s)", planned.path.name, planned.arguments,
                 "" if planned.arguments == 1 else "s")
    ctx.log.debug("script path: %s", planned.path)
    _remember(ctx, planned.path)
    try:
        result = runner.run([planned.step], planned.cwd, save=runner.both(save_file, log), duration=duration,
                            out=ctx.ui.output, stop=ctx.ui.stop, direct=ctx.ui.direct)
    finally:
        if save_file is not None:
            save_file.close()
    act_running.finish(ctx, "script", planned.path.name, result, 1, duration_text)
    return result
