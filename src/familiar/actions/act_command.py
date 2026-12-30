# SPDX-License-Identifier: Apache-2.0
"""A new command of the project configuration ([[commands]], see familiar.project): written at its end, so the user
does not have to know the format of the file. What is there stays as it is."""

import os
import re
import shlex

from ..project import adding, fill
from ..common.errors import ConfigError, FamiliarError, UsageError
from . import act_config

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


def create(ctx, name, run, about="", group=None, interrupts=None, role=None, dry_run=False):
    """familiar command create; run: the program and its arguments, as they are; role: the role of the board it is
    for. The trust does not change: familiar asks about a changed file before the next run. warnings: for the
    user, the command is written all the same."""
    proj = act_config.need_project(ctx)
    if not run:
        raise UsageError("give the command after --, e.g. familiar command create NAME -- west build -b BOARD APP")
    role = role or None
    if role is not None and proj.roles and role not in proj.roles:
        raise UsageError(f"no role '{role}' (roles: {', '.join(proj.roles)}): the roles of the project are in "
                         "[[roles]] of its file")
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
