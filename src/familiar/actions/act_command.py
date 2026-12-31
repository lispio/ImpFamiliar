# SPDX-License-Identifier: Apache-2.0
"""A command of the project configuration ([[commands]], see familiar.project) written by familiar, so the user
does not have to know the format of the file: a new one at its end, one changed or taken away in its own lines.
What is there besides stays as it is."""

import os
import re
import shlex

from ..project import adding, fill, pipeline
from ..common import paths
from ..common.errors import ConfigError, FamiliarError, UsageError
from . import act_config, act_output

_PORT = re.compile(r"/dev/(?:tty(?:ACM|USB)\d+|serial/\S+)")  # of a board: the number changes
_QUOTED = re.compile(r"""\\.|'[^']*'|"((?:\\.|[^"\\])*)\"""", re.DOTALL)  # group 1: what is in double quotes


def read(text):
    """The arguments of a command pasted as it is in the terminal: the quotes, the lines that end with \\ and ~/ work
    as there. What only a shell does (pipes, $NAME, ...) is refused: familiar runs a program, without a shell."""
    text = re.sub(r"\\\r?\n", " ", text).strip()
    try:
        run = shlex.split(text)
    except ValueError:
        raise UsageError("a quote in the command is not closed, or it ends with \\") from None
    if not run:
        raise UsageError("the command is empty")
    in_quotes = " ".join(m[1] or "" for m in _QUOTED.finditer(text))
    found = re.search(r"[|&;<>()`$\n]", _QUOTED.sub(" ", text)) or re.search(r"[`$]", in_quotes)
    if found:
        what = "a second line" if found[0] == "\n" else found[0]
        raise UsageError(f"{what} in the command needs a shell, and familiar runs a program without one: put the "
                         "character in single quotes, or write this command in the file yourself, with shell = true")
    if re.match(r"\w+=", run[0]):
        raise UsageError(f"{run[0].partition('=')[0]}=... before the program needs a shell: put env before it")
    return [os.path.expanduser(argument) if argument.startswith("~/") else argument for argument in run]


def _warnings(run, interrupts):
    found = []
    fixed = next((m[0] for m in map(_PORT.search, run) if m), None)
    if fixed:
        found.append(f"{fixed} may be another board next time; {{port}} in its place is the port of the board you "
                     "choose")
    if re.search(r"--dev-id[ =]\{port\}", " ".join(run)):  # west flash: J-Link, ST-Link
        found.append("--dev-id takes the USB serial number of the programmer: {probe}, not {port}")
    if fill.needs_board(run) and not interrupts:
        found.append("there will be no question before it runs on a board; if it stops what runs there (a flash), say "
                     "so: --interrupts TEXT, in the TUI: flash")
    return found


def _check_role(proj, role):
    if role and proj.roles and role not in proj.roles:
        raise UsageError(f"no role '{role}' (roles: {', '.join(proj.roles)}): the roles of the project are in "
                         "[[roles]] of its file")


def write_changed(ctx, path, new_text, question, data, yes):
    """The change shown (data: warnings, diff) and asked first; then the whole file written, its rights kept."""
    details = [*(f"warning: {text}" for text in data["warnings"]), *data["diff"]]
    if not ctx.ui.confirm(question, details, yes):
        raise FamiliarError("nothing was written")
    try:
        paths.write_private(path, new_text)
    except OSError as e:
        raise FamiliarError(f"{path}: cannot be written ({e.strerror})") from None


def lost_comments(comments):
    return [f"its comments in the lines that change go: {' '.join(comments)}"] if comments else []


def edit(ctx, name, run=None, about=None, group=None, interrupts=None, role=None, dry_run=False, yes=False):
    """familiar command edit: what is given takes the place of what is written ("" takes it away), the rest of the
    command, and of the file, stays in its lines; run: the program and its arguments (None: as it is). The change is
    shown and asked first. The trust does not change: familiar asks about a changed file before the next run."""
    proj = act_config.need_project(ctx)
    command = act_output.command_of(proj, name)
    if run is not None and (command.shell or len(command.steps) > 1):
        raise UsageError(f"command '{name}' has {'a shell' if command.shell else 'several steps'}: change them in "
                         f"{proj.path.name} yourself; nothing was written")
    values = {key: value or None for key, value in
              (("group", group), ("help", about), ("interrupts", interrupts), ("role", role)) if value is not None}
    if run is not None:
        if not run:
            raise UsageError("give the command after --, e.g. familiar command edit NAME -- west build -b BOARD APP")
        values["run"] = list(run)
    if not values:
        raise UsageError("give what changes: --group, --about, --interrupts, --role, or the command after --")
    _check_role(proj, values.get("role"))
    if not command.board and (values.get("interrupts") or fill.needs_board(values.get("run", ()))):
        values["board"] = True
    try:
        found = adding.changed(proj, proj.path.read_bytes().decode(), name, values)
    except UnicodeDecodeError:
        raise ConfigError(f"{proj.path}: not a text file (UTF-8)") from None
    warnings = lost_comments(found["comments"])
    if "run" in values and tuple(values["run"]) != command.steps[0]:  # only when what it runs changes
        warnings += _warnings(values["run"], values.get("interrupts", command.interrupts))
    data = {"name": name, "file": str(proj.path), "written": not dry_run, "diff": found["diff"], "warnings": warnings}
    if not dry_run:
        write_changed(ctx, proj.path, found["text"], f"Change command '{name}' in {proj.path.name}?", data, yes)
        ctx.log.info("command changed: %s", name)
    return data


def remove(ctx, name, dry_run=False, yes=False):
    """familiar command remove: the command taken out of the file, after a question; a pipeline with a step on it is a
    warning (the pipelines are not read until that step changes). Its history stays."""
    proj = act_config.need_project(ctx)
    act_output.command_of(proj, name)
    try:
        found = adding.removed(proj, proj.path.read_bytes().decode(), name)
    except UnicodeDecodeError:
        raise ConfigError(f"{proj.path}: not a text file (UTF-8)") from None
    used = pipeline.users(proj.pipelines.by_name, "run", name) if proj.pipelines else []
    warnings = [pipeline_warning(used, proj.pipelines.path.name)] if used else []
    data = {"name": name, "file": str(proj.path), "written": not dry_run, "diff": found["diff"], "warnings": warnings}
    if not dry_run:
        write_changed(ctx, proj.path, found["text"], f"Remove command '{name}' from {proj.path.name}?", data, yes)
        ctx.log.info("command removed: %s", name)
    return data


def pipeline_warning(used, file):
    """What a remove does to the pipelines used (names) that run what goes: the project is refused until they change."""
    steps = "that step" if len(used) == 1 else "those steps"
    return f"pipeline {', '.join(used)} runs it: until you change {steps} in {file}, familiar refuses the project"


def changed_lines(data, kind="command", removed=False):
    """The result of edit or remove (of a command or a pipeline) as lines to read (the command line and the TUI)."""
    if not data["written"]:
        return [f"{data['file']} would change:", *data["diff"]]
    if removed:
        return [f"{kind} '{data['name']}' removed from {data['file']}"]
    see = f"familiar run {data['name']}" if kind == "command" else f"familiar pipeline run {data['name']}"
    return [f"{kind} '{data['name']}' changed in {data['file']}", f"see what it would run: {see} --dry-run"]


def create(ctx, name, run, about="", group=None, interrupts=None, role=None, dry_run=False):
    """familiar command create; run: the program and its arguments, as they are; role: the role of the board it is
    for. The trust does not change: familiar asks about a changed file before the next run. warnings: for the
    user, the command is written all the same."""
    proj = act_config.need_project(ctx)
    if not run:
        raise UsageError("give the command after --, e.g. familiar command create NAME -- west build -b BOARD APP")
    role = role or None
    _check_role(proj, role)
    try:
        text = adding.added(proj, proj.path.read_bytes().decode(), name, list(run), about, group, interrupts, role)
        data = {"name": name, "file": str(proj.path), "workdir": str(proj.workdir), "role": role,
                "written": not dry_run, "text": text, "warnings": _warnings(run, interrupts)}
        if dry_run:
            return data
        with proj.path.open("a", encoding="utf-8") as f:  # at the end: the rest of the file is not written again
            f.write(text)
    except UnicodeDecodeError:
        raise ConfigError(f"{proj.path}: not a text file (UTF-8)") from None
    except OSError as e:
        raise FamiliarError(f"{proj.path}: cannot be written ({e.strerror})") from None
    ctx.log.info("command created: %s", name)
    return data


def create_lines(data):
    """The result of create as lines to read (the command line and the TUI)."""
    if not data["written"]:
        return [f"{data['file']} would get:", *data["text"].splitlines()]
    return [f"command '{data['name']}' added to {data['file']}; it runs in {data['workdir']}",
            f"see what it would run: familiar run {data['name']} --dry-run"]
