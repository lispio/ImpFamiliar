# SPDX-License-Identifier: Apache-2.0
"""A command of the project configuration written by familiar: a new one as the text to put at the end of the file
(familiar command create), one changed or taken away in its own lines (command edit, command remove)."""

from ..config.writing import changed_entry, new_entry, removed_entry
from .fill import needs_board
from .loading import read_commands
from .model import BUILTINS


def _check(project):
    """check(entries) of the [[commands]] of project, as when the file is read."""
    return lambda entries: read_commands(project.path, entries, project.variants, BUILTINS + tuple(project.paths))


def added(project, text, name, run, about="", group=None, interrupts=None, role=None):
    """The text to put at the end of text, the project configuration, for one more command; run: its arguments, with
    values like {port} in them. One that uses a value of the board, or interrupts it, works on a board; role: the
    role of the board it is for (a board with another one is a warning before it runs)."""
    board = bool(interrupts) or needs_board(run)
    entry = {"name": name, "group": group, "help": about, "board": board, "role": role, "interrupts": interrupts,
             "run": run}
    entry = {key: value for key, value in entry.items() if value or key in ("name", "run")}
    return new_entry(project.path, text, "project", "commands", entry, _check(project))


def changed(project, text, name, values):
    """The command name of text with values: {key: its new value, or None to take it away}; as
    config.writing.changed_entry gives it."""
    return changed_entry(project.path, text, "project", "commands", name, values, _check(project))


def removed(project, text, name):
    """text without the command name; as config.writing.removed_entry gives it."""
    return removed_entry(project.path, text, "project", "commands", name)
