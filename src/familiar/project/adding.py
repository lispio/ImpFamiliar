# SPDX-License-Identifier: Apache-2.0
"""A new command for the project configuration, as the text to put at the end of the file (familiar command create)."""

from ..config.writing import new_entry
from .fill import needs_board
from .loading import read_commands
from .model import BUILTINS


def added(project, text, name, run, about="", group=None, interrupts=None, role=None):
    """The text to put at the end of text, the project configuration, for one more command; run: its arguments, with
    values like {port} in them. One that uses a value of the board, or interrupts it, works on a board; role: the
    role of the board it is for (a board with another one is a warning before it runs)."""
    board = bool(interrupts) or needs_board(run)
    entry = {"name": name, "group": group, "help": about, "board": board, "role": role, "interrupts": interrupts,
             "run": run}
    entry = {key: value for key, value in entry.items() if value or key in ("name", "run")}
    return new_entry(
        project.path, text, "project", "commands", entry,
        lambda entries: read_commands(project.path, entries, project.variants, BUILTINS + tuple(project.paths)))
