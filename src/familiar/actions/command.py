# SPDX-License-Identifier: Apache-2.0
"""A new command of the project configuration ([[commands]], see familiar.project): written at its end, so the user
does not have to know the format of the file. What is there stays as it is."""

import re

from .. import project
from ..errors import ConfigError, FamiliarError, UsageError
from . import config

_PORT = re.compile(r"/dev/(?:tty(?:ACM|USB)\d+|serial/\S+)")  # of a board: the number changes


def create(ctx, name, run, about="", group=None, interrupts=None, dry_run=False):
    """familiar command create; run: the program and its arguments, as they are. The trust does not change: familiar
    asks about a changed file before the next run."""
    proj = config.need_project(ctx)
    if not run:
        raise UsageError("give the command after --, e.g. familiar command create NAME -- west build -b BOARD APP")
    try:
        text = project.added(proj, proj.path.read_bytes().decode(), name, list(run), about, group, interrupts)
        data = {"name": name, "file": str(proj.path), "workdir": str(proj.workdir), "written": not dry_run,
                "text": text}
        fixed = next((m[0] for m in map(_PORT.search, run) if m), None)
        if fixed:
            ctx.ui.notice(f"warning: {fixed} may be another board next time; {{port}} in its place is the port of the "
                          "board you choose")
        if project.needs_board(run) and not interrupts:
            ctx.ui.notice("warning: there will be no question before it runs on a board; if it stops what runs there "
                          "(a flash), add --interrupts TEXT")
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
