# SPDX-License-Identifier: Apache-2.0
"""The pipelines of a project: commands, scripts and the monitor, one after another, under one name. They are in a
file of their own, in the folder of the project, which the project configuration names:

    [project]
    pipelines = "pipelines.toml"

The file:

    [familiar]
    format = "v1"

    [project]
    name = "Imp Lab"     # whose pipelines these are, for who opens this file alone: the name in familiar.toml

    [[pipelines]]
    name = "check"
    help = "test, build, flash and watch the start"
    steps = [
        { run = "test" },
        { run = "build", variant = "nexus-web" },
        { run = "flash", variant = "nexus-web", role = "nexus" },
        { monitor = true, role = "nexus", reset = true, duration = "20s", save = true },
        { script = "check-log.py", args = ["{saved}"] },
    ]

A step is one of:

    run = "NAME"       a command of [[commands]]; variant = "..." when it needs one
    script = "NAME"    a script of the scripts folders, as familiar script run takes it: NAME or FOLDER/NAME
    monitor = true     what a board writes; reset = true restarts the board first

args: the arguments after --, for a script and for a command with args = true. {project}, {builds} and the other
values may be used in them, as in default_args. "{saved}", an argument of its own, is the file saved by the last step
before with save = true: a file for each board, when there were several, as so many arguments.

role: a step on a board (a command with board = true, the monitor) is done on every connected board that has this
role as its main one, a board after another; extra = true: also on those that have it as an extra role. Without
role: the role of the variant, when it has one.

duration and save: as --duration and --save. What never ends by itself (the monitor, a command with endless = true)
needs a duration, unless it is the last step: then the user ends it. For any other step duration is a limit: one that
takes longer is stopped, and the pipeline with it.

Everything named here is checked when the file is read. Two things are not, as they depend on the computer or on the
steps before: whether a script is there, and the needs of a command.
"""

from dataclasses import dataclass
from pathlib import Path

from . import card, config, runner
from .card import NAME
from .errors import ConfigError, UsageError
from .template import placeholders

SAVED = "{saved}"  # in args: the files saved by the last step before that saves
_KINDS = {  # what a step may say, by what it is
    "run": ("run", "variant", "args", "role", "extra", "duration", "save"),
    "script": ("script", "args", "duration", "save"),
    "monitor": ("monitor", "role", "extra", "reset", "duration", "save"),
}


@dataclass(frozen=True)
class Step:
    kind: str  # "run", "script" or "monitor"
    name: str | None = None  # the command or the script
    variant: str | None = None
    args: tuple | None = None  # templates; None: not given
    role: str | None = None  # only a step on a board
    extra: bool = False
    reset: bool = False
    duration: str | None = None  # as written, e.g. "20s"
    save: bool = False

    def label(self):
        """What the step does, e.g. "flash blinky", "script report.py", "monitor"."""
        kind = None if self.kind == "run" else self.kind
        return " ".join(part for part in (kind, self.name, self.variant) if part)


@dataclass(frozen=True)
class Pipeline:
    name: str
    help: str
    steps: tuple  # of Step


@dataclass(frozen=True)
class Pipelines:
    path: Path
    project: str  # the name of the project, as this file has it
    by_name: dict  # name -> Pipeline


def _fail(path, where, message):
    raise ConfigError(f"{path}: {where}: {message}")


def _args(path, where, args, values, saved, variant_set=None, variant=None):
    """values: the names that may be used; saved: whether a step before saves its output; variant_set, variant: those
    of the command, or None."""
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        _fail(path, where, 'args is a list of arguments, e.g. ["-s", "sample.basic.helloworld"]')
    if SAVED in args and not saved:
        _fail(path, where, f"args: {SAVED} needs a step before this one with save = true")
    for key in (key for argument in args if argument != SAVED for key in placeholders(argument)):
        if key == "saved":
            _fail(path, where, f'args: {SAVED} must be an argument of its own ("{SAVED}"): it may be several files')
        set_name, _, field = key.partition(".")
        if key not in values and not (variant and field and set_name == variant_set and field in variant.values):
            _fail(path, where, f"args: unknown value {{{key}}} (known: {', '.join(f'{{{v}}}' for v in values)})")
    return tuple(args)


def _run(path, where, entry, project, values, saved):
    """(the variant, the arguments, whether it works on a board, whether it ends by itself) of a step with run."""
    command = project.commands.get(entry["run"])
    if command is None:
        _fail(path, where, f"no command '{entry['run']}' (see [[commands]])")
    name, variant = entry.get("variant"), None
    if command.variant is None and name is not None:
        _fail(path, where, f"command '{command.name}' takes no variant")
    if command.variant is not None:
        variants = project.variants[command.variant]
        if name not in variants:
            _fail(path, where, (f"no variant '{name}'" if name else f"command '{command.name}' needs a variant")
                  + f" (variants: {', '.join(variants)})")
        variant = variants[name]
    if "args" in entry and not command.args:
        _fail(path, where, f"args is for a command with args = true, '{command.name}' is not one")
    args = _args(path, where, entry["args"], values, saved, command.variant, variant) if "args" in entry else None
    return variant, args, command.board, not command.endless


def _role(path, where, entry, variant, roles):
    role = entry.get("role") or (variant.values.get("role") if variant else None)
    if not role:
        _fail(path, where, "role is required: the step works on the connected boards with this role")
    if roles and role not in roles:
        _fail(path, where, f"no role '{role}' (roles: {', '.join(roles)})")
    return role


def _step(path, where, entry, last, saved, project, values):
    """last: no step after it; saved: a step before it saves its output."""
    kinds = [kind for kind in _KINDS if kind in entry]
    if len(kinds) != 1:
        _fail(path, where, 'give one of: run = "COMMAND", script = "SCRIPT", monitor = true')
    kind = kinds[0]
    for key, value in entry.items():
        if key not in _KINDS[kind]:
            _fail(path, where, f"unknown key '{key}' for a step with {kind} (allowed: {', '.join(_KINDS[kind])})")
        if key in ("extra", "reset", "save") and not isinstance(value, bool):
            _fail(path, where, f"{key} must be true or false")
        if key in ("run", "script", "variant", "role") and not (isinstance(value, str) and value.strip()):
            _fail(path, where, f"{key} must be a name")
    variant, args, on_board, ends = None, None, False, True
    if kind == "run":
        variant, args, on_board, ends = _run(path, where, entry, project, values, saved)
    elif kind == "script":
        args = _args(path, where, entry.get("args", []), values, saved)
    else:
        if entry["monitor"] is not True:
            _fail(path, where, "monitor must be true")
        on_board, ends = True, False
    if not on_board and ("role" in entry or "extra" in entry):
        _fail(path, where, f"role and extra are for a command with board = true, '{entry['run']}' is not one")
    role = _role(path, where, entry, variant, project.roles) if on_board else None
    if "duration" in entry:
        try:
            runner.parse_duration(entry["duration"] if isinstance(entry["duration"], str) else "")
        except UsageError:
            _fail(path, where, 'duration must be a time: a whole number with s, m, h or d, e.g. "30s"')
    elif not ends and not last:
        _fail(path, where, "duration is required: the step never ends by itself, and there are steps after it")
    return Step(kind, None if kind == "monitor" else entry[kind], entry.get("variant"), args, role,
                entry.get("extra", False), entry.get("reset", False), entry.get("duration"), entry.get("save", False))


def _parse(path, data, project, values):
    """{name: Pipeline} of [[pipelines]]."""
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        _fail(path, "pipelines", "must be a list of entries: [[pipelines]]")
    found = {}
    for number, entry in enumerate(data, 1):
        name = entry.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name):
            _fail(path, f"pipelines entry {number}", "name is required: letters, digits, - and _")
        where = f"pipeline '{name}'"
        if name in found:
            _fail(path, where, "this name is used twice")
        for key in entry:
            if key not in ("name", "help", "steps"):
                _fail(path, where, f"unknown key '{key}' (allowed: help, name, steps)")
        if not isinstance(entry.get("help", ""), str):
            _fail(path, where, "help must be a string")
        steps = entry.get("steps")
        if not isinstance(steps, list) or not steps or not all(isinstance(s, dict) for s in steps):
            _fail(path, where, 'steps is a list of steps, e.g. [{ run = "build" }, { run = "test" }]')
        found[name] = Pipeline(name, entry.get("help", ""), tuple(
            _step(path, f"{where} step {n}", step, n == len(steps), any(s.get("save") for s in steps[:n - 1]),
                  project, values)
            for n, step in enumerate(steps, 1)))
    return found


def load(project, name, values):
    """The Pipelines in the file name of the folder of the project (its Project: the commands, variants and roles);
    values: the names args may use."""
    if not name or Path(name).is_absolute():
        _fail(project.path, "[project]", 'pipelines must be a file in the folder of the project, e.g. "pipelines.toml"')
    problem = card.file_problem(project.folder, name)
    if problem:
        _fail(project.path, "[project]", f"pipelines: {problem}")
    path = (project.folder / name).resolve()
    data = config.load(path, "pipelines")
    owner = data.get("project", {}).get("name", "")
    if not owner.strip() or not owner.isprintable():
        _fail(path, "[project]", "name is required: the name of the project these pipelines are of, one line of text")
    return Pipelines(path, owner, _parse(path, data.get("pipelines", []), project, values))


def name_problem(project):
    """The file of the pipelines names another project than the project configuration does; None when it does not.
    Only a warning: the name is for people."""
    found, own = project.pipelines, project.card.name
    if found is None or own is None or found.project == own:
        return None
    return f"{found.path.name} is of the project '{found.project}', {project.path.name} of '{own}'"
