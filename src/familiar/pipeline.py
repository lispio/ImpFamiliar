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
    pipeline = "NAME"  another pipeline of this file, all its steps; one that runs others cannot be run by another

args: the arguments after --, for a script and for a command with args = true. {project}, {builds} and the other
values may be used in them, as in default_args. "{saved}", an argument of its own, is the file saved by the last step
before with save = true: a file for each board, when there were several, as so many arguments. A pipeline that was
run as a step gives the files it would have for a step after its last one; in it only its own files are known.

role: a step on a board (a command with board = true, the monitor) is done on every connected board that has this
role as its main one, a board after another; extra = true: also on those that have it as an extra role. Without
role: the role of the variant, when it has one.

parallel: what is in it starts at once, and the next step starts when all of it has ended:

    { run = "flash", variant = "node", role = "node", parallel = true }      on all its boards at once

    { parallel = [                                                           these steps at once, each on all its boards
        { run = "flash", variant = "nexus-web", role = "nexus" },
        { run = "flash", variant = "node", role = "node", delay = "10s" },
    ] }

    { parallel = [ { pipeline = "master" }, { pipeline = "sensor" } ] }      each goes through its steps on its own

There are no groups in a group, and a board is in one step of a group only. When one of them fails, the others go on to
their end; then the pipeline ends. familiar does not know whether a command may run several times at once (e.g. two that
write to the same build folder): who writes the pipeline does.

delay: wait this long before the step starts (once, not before each of its boards), e.g. "10s"; in a group from the
start of the group; next to parallel = [...]: the whole group waits. It is only a time: nothing is checked after it.

duration and save: as --duration and --save. What never ends by itself (the monitor, a command with endless = true)
needs a duration, unless it is the last step: then the user ends it. For any other step duration is a limit: one that
takes longer is stopped, and the pipeline with it.

familiar pipeline create writes one more at the end of the file (added); the ones there are changed only by hand.

Everything named here is checked when the file is read. Two things are not, as they depend on the computer or on the
steps before: whether a script is there, and the needs of a command.
"""

import tomllib
from dataclasses import dataclass, replace
from itertools import groupby
from pathlib import Path

from . import card, config, runner
from .config import fail, known, named
from .errors import ConfigError, UsageError
from .template import placeholders

SAVED = "{saved}"  # in args: the files saved by the last step before that saves
_KINDS = {  # what a step may say, by what it is
    "run": ("run", "variant", "args", "role", "extra", "duration", "save", "parallel", "delay"),
    "script": ("script", "args", "duration", "save", "parallel", "delay"),
    "monitor": ("monitor", "role", "extra", "reset", "duration", "save", "parallel", "delay"),
    "pipeline": ("pipeline", "delay"),
}


def label(kind, name, variant):
    """What a step does, e.g. "flash blinky", "script report.py", "monitor"."""
    return " ".join(part for part in (None if kind == "run" else kind, name, variant) if part)


@dataclass(frozen=True)
class Step:
    """One step, checked. Those of a group are Steps with the same number; for one with inner see _with_inner."""

    kind: str  # "run", "script", "monitor" or "pipeline"
    name: str | None = None  # the command, the script or the pipeline
    variant: str | None = None
    args: tuple | None = None  # templates; None: not given
    role: str | None = None  # only a step on a board
    extra: bool = False
    reset: bool = False
    duration: str | None = None  # as written, e.g. "20s"
    save: bool = False
    number: int = 1  # from 1; the steps of a group (parallel = [...]) have the same one
    parallel: bool = False  # on all its boards at once, and at once with the other steps of its number
    delay: str | None = None  # as duration; with the one of its group
    inner: object = None  # the Pipeline it runs, of a step with pipeline

    def label(self):
        return label(self.kind, self.name, self.variant)


@dataclass(frozen=True)
class Pipeline:
    name: str
    help: str
    steps: tuple  # of Step, in their order

    @property
    def count(self):
        """How many steps it has; a group is one."""
        return self.steps[-1].number


def grouped(steps, step_of=lambda step: step):
    """The steps with the same number together: [[step, ...], ...]; step_of: the Step of what is in steps."""
    return [list(found) for _, found in groupby(steps, key=lambda item: step_of(item).number)]


def leaves(steps):
    """The steps without those that run a pipeline, and with the steps of these in their places."""
    for step in steps:
        yield from leaves(step.inner.steps) if step.inner else [step]


@dataclass(frozen=True)
class Pipelines:
    path: Path
    project: str  # the name of the project, as this file has it
    by_name: dict  # name -> Pipeline


def _args(path, where, args, values, saved, variant_set=None, variant=None):
    """values: the names that may be used; saved: whether a step before saves its output; variant_set, variant: those
    of the command, or None."""
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        fail(path, where, 'args is a list of arguments, e.g. ["-s", "sample.basic.helloworld"]')
    if SAVED in args and not saved:
        fail(path, where, f"args: {SAVED} needs a step before this one with save = true")
    for key in (key for argument in args if argument != SAVED for key in placeholders(argument)):
        if key == "saved":
            fail(path, where, f'args: {SAVED} must be an argument of its own ("{SAVED}"): it may be several files')
        set_name, _, field = key.partition(".")
        if key not in values and not (variant and field and set_name == variant_set and field in variant.values):
            fail(path, where, f"args: unknown value {{{key}}} (known: {', '.join(f'{{{v}}}' for v in values)})")
    return tuple(args)


def _run(path, where, entry, project, values, saved):
    """(the variant, the arguments, whether it works on a board, whether it ends by itself) of a step with run."""
    command = project.commands.get(entry["run"])
    if command is None:
        fail(path, where, f"no command '{entry['run']}' (see [[commands]])")
    name, variant = entry.get("variant"), None
    if command.variant is None and name is not None:
        fail(path, where, f"command '{command.name}' takes no variant")
    if command.variant is not None:
        variants = project.variants[command.variant]
        if name not in variants:
            fail(path, where, (f"no variant '{name}'" if name else f"command '{command.name}' needs a variant")
                  + f" (variants: {', '.join(variants)})")
        variant = variants[name]
    if "args" in entry and not command.args:
        fail(path, where, f"args is for a command with args = true, '{command.name}' is not one")
    args = _args(path, where, entry["args"], values, saved, command.variant, variant) if "args" in entry else None
    return variant, args, command.board, not command.endless


def _role(path, where, entry, variant, roles):
    role = entry.get("role") or (variant.values.get("role") if variant else None)
    if not role:
        fail(path, where, "role is required: the step works on the connected boards with this role")
    if roles and role not in roles:
        fail(path, where, f"no role '{role}' (roles: {', '.join(roles)})")
    return role


def _time(path, where, entry, key):
    """The seconds of duration or delay; 0 without it."""
    if key not in entry:
        return 0
    try:
        return runner.parse_duration(entry[key] if isinstance(entry[key], str) else "")
    except UsageError:
        fail(path, where, f'{key} must be a time: a whole number with s, m, h or d, e.g. "30s"')


def _step(path, where, entry, number, last, saved, project, values, group=None):
    """number, last: its place, and no step after it; saved: a step before it saves its output; group: the group it is
    in (its entry), or None."""
    kinds = [kind for kind in _KINDS if kind in entry]
    if len(kinds) != 1:
        fail(path, where, 'give one of: run = "COMMAND", script = "SCRIPT", monitor = true, pipeline = "PIPELINE"')
    kind = kinds[0]
    for key, value in entry.items():
        if key not in _KINDS[kind]:
            fail(path, where, f"unknown key '{key}' for a step with {kind} (allowed: {', '.join(_KINDS[kind])})")
        if key == "parallel" and group is not None:
            fail(path, where, "parallel: the steps of a group start at once already; there are no groups in a group")
        if key in ("extra", "reset", "save", "parallel") and not isinstance(value, bool):
            fail(path, where, f"{key} must be true or false")
        if key in ("run", "script", "pipeline", "variant", "role") and not (isinstance(value, str) and value.strip()):
            fail(path, where, f"{key} must be a name")
    variant, args, on_board, ends = None, None, False, True
    if kind == "run":
        variant, args, on_board, ends = _run(path, where, entry, project, values, saved)
    elif kind == "script":
        args = _args(path, where, entry.get("args", []), values, saved)
    elif kind == "monitor":
        if entry["monitor"] is not True:
            fail(path, where, "monitor must be true")
        on_board, ends = True, False
    if not on_board and ("role" in entry or "extra" in entry):
        fail(path, where, f"role and extra are for a command with board = true, '{entry['run']}' is not one")
    role = _role(path, where, entry, variant, project.roles) if on_board else None
    if entry.get("parallel") and not on_board:
        fail(path, where, "parallel = true is for a step on boards: all of them at once; "
             "several steps at once: { parallel = [{ ... }, { ... }] }")
    if not _time(path, where, entry, "duration") and not ends and not last:
        fail(path, where, "duration is required: the step never ends by itself, and there are steps after it")
    delays = [e["delay"] for e in (group or {}, entry) if _time(path, where, e, "delay")]
    delay = delays[0] if len(delays) == 1 else f"{sum(map(runner.parse_duration, delays))}s" if delays else None
    return Step(kind, None if kind == "monitor" else entry[kind], entry.get("variant"), args, role,
                entry.get("extra", False), entry.get("reset", False), entry.get("duration"), entry.get("save", False),
                number, group is not None or entry.get("parallel", False), delay)


def _is_steps(steps):
    return isinstance(steps, list) and bool(steps) and all(isinstance(s, dict) for s in steps)


def _all(entries):
    """The entries of steps, those of the groups too; what is not a step is checked elsewhere."""
    for entry in entries if _is_steps(entries) else ():
        yield from _all(entry["parallel"]) if isinstance(entry.get("parallel"), list) else [entry]


def _steps(path, where, entries, project, values, saving):
    """The Steps of a pipeline, those of its groups one after another; saving: the pipelines with a step that saves."""
    found, saved = [], False
    for number, entry in enumerate(entries, 1):
        here, last = f"{where} step {number}", number == len(entries)
        if isinstance(entry.get("parallel", False), bool):
            steps = [_step(path, here, entry, number, last, saved, project, values)]
        else:
            known(path, here, entry, ("parallel", "delay"))
            if not _is_steps(entry["parallel"]):
                fail(path, here, 'parallel is true, or a list of steps, e.g. [{ run = "build" }, { run = "test" }]')
            steps = [_step(path, f"{here}, parallel {n}", step, number, last, saved, project, values, entry)
                     for n, step in enumerate(entry["parallel"], 1)]
        found += steps
        saved = saved or any(step.save or (step.kind == "pipeline" and step.name in saving) for step in steps)
    return tuple(found)


def _with_inner(path, found, project):
    """The pipelines with the ones their steps run, which may be anywhere in the file."""
    def inner(where, step, last):
        if step.kind != "pipeline":
            return step
        other = found.get(step.name)
        if other is None:
            fail(path, where, f"no pipeline '{step.name}' (pipelines: {', '.join(found)})")
        if any(s.kind == "pipeline" for s in other.steps):
            fail(path, where, f"pipeline '{step.name}' runs other pipelines itself, so no other can run it")
        if not last and any(_never_ends(s, project) for s in other.steps):
            fail(path, where, f"pipeline '{step.name}' never ends by itself (its last step has no duration), and there "
                 "are steps after it")
        return replace(step, inner=other)

    return {name: replace(p, steps=tuple(inner(f"pipeline '{name}' step {s.number}", s, s.number == p.count)
                                         for s in p.steps)) for name, p in found.items()}


def _never_ends(step, project):
    return step.duration is None and (
        step.kind == "monitor" or (step.kind == "run" and project.commands[step.name].endless))


def _parse(path, data, project, values):
    """{name: Pipeline} of [[pipelines]]."""
    found, entries = {}, list(named(path, "pipelines", data, "pipeline"))
    saving = {name for name, _, entry in entries if any(s.get("save") is True for s in _all(entry.get("steps")))}
    for name, where, entry in entries:
        known(path, where, entry, ("name", "help", "steps"))
        if not isinstance(entry.get("help", ""), str):
            fail(path, where, "help must be a string")
        steps = entry.get("steps")
        if not _is_steps(steps):
            fail(path, where, 'steps is a list of steps, e.g. [{ run = "build" }, { run = "test" }]')
        found[name] = Pipeline(name, entry.get("help", ""), _steps(path, where, steps, project, values, saving))
    return _with_inner(path, found, project)


def load(project, name, values):
    """The Pipelines in the file name of the folder of the project (its Project: the commands, variants and roles);
    values: the names args may use."""
    if not name or Path(name).is_absolute():
        fail(project.path, "[project]", 'pipelines must be a file in the folder of the project, e.g. "pipelines.toml"')
    problem = card.file_problem(project.folder, name)
    if problem:
        fail(project.path, "[project]", f"pipelines: {problem}")
    path = (project.folder / name).resolve()
    data = config.load(path, "pipelines")
    owner = data.get("project", {}).get("name", "")
    if not owner.strip() or not owner.isprintable():
        fail(path, "[project]", "name is required: the name of the project these pipelines are of, one line of text")
    return Pipelines(path, owner, _parse(path, data.get("pipelines", []), project, values))


# --- a new pipeline (familiar pipeline create) -----------------------------------------------------------------------

def read_step(text):
    """The entry of a step written as in the file, e.g. { run = "build", variant = "small" }; what it says is checked
    with its pipeline (added)."""
    try:
        data = tomllib.loads(f"step = {text}")
    except tomllib.TOMLDecodeError:
        data = {}
    if set(data) != {"step"} or not isinstance(data["step"], dict):
        raise UsageError(f"not a step: {text} (as in the file of the pipelines, in quotes: "
                         """'{ run = "build", variant = "small" }')""")
    return data["step"]


def _toml(value, indent=""):
    """A value of a step as it is written in the file; the steps of a group each in a line of its own."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{key} = {_toml(v, indent)}" for key, v in value.items()) + " }"
    if isinstance(value, list) and any(isinstance(v, dict) for v in value):
        return "[\n" + "".join(f"{indent}    {_toml(v, indent + '    ')},\n" for v in value) + f"{indent}]"
    return config.toml_string(value)


def head_text(name):
    """The start of a new file of pipelines; name: of the project."""
    return (f"[familiar]\nformat = {config.toml_string(config.FORMAT_TEXT)}\n\n"
            f"[project]\nname = {config.toml_string(name)}\n")


def added(project, path, text, values, name, about, steps):
    """The text to put at the end of text, the file path of the pipelines of the project, for one more pipeline; steps:
    entries, as read_step gives them; values: as in load. All of it is checked first, as when the file is read."""
    data = config.parse(text, path, "pipelines")
    entry = {"name": name} | ({"help": about} if about else {}) | {"steps": steps}
    data["pipelines"] = [*config.entries(path, "pipelines", data.get("pipelines", [])), entry]
    try:
        _parse(path, data["pipelines"], project, values)
    except ConfigError as e:
        raise UsageError(f"{e}; nothing was written") from None
    new = ("" if not text or text.endswith("\n") else "\n") + "\n[[pipelines]]\n" + "".join(
        f"{key} = {_toml(value)}\n" for key, value in entry.items())
    try:
        same = tomllib.loads(text + new) == data
    except tomllib.TOMLDecodeError:  # e.g. pipelines = [...] in place of [[pipelines]]
        same = False
    if not same:
        raise ConfigError(f"{path}: written in a way familiar does not change; nothing was written, add this yourself:"
                          f"\n{new}")
    return new


def name_problem(project):
    """The file of the pipelines names another project than the project configuration does; None when it does not.
    Only a warning: the name is for people."""
    found, own = project.pipelines, project.card.name
    if found is None or own is None or found.project == own:
        return None
    return f"{found.path.name} is of the project '{found.project}', {project.path.name} of '{own}'"
