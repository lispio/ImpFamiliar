# SPDX-License-Identifier: Apache-2.0
"""familiar board history: what was done with the boards (familiar.history), written down by the other actions."""

import time
from contextlib import contextmanager
from datetime import datetime

from ..boards import inventory
from ..history import board_history, journal
from ..common.errors import FamiliarError, UsageError
from .act_config import need_project

LAST = 20  # how many events are shown when nothing else is said


def project_name(ctx):
    """The name the events of this project have: its own, or that of its folder; None without a project."""
    return (ctx.project.card.name or ctx.project.folder.name) if ctx.project else None


def add(ctx, event, board, **values):
    """Write an event down. The history never stops the work: when it cannot be written, a warning."""
    try:
        board_history.add(event, board, folder=ctx.history_folder, profile=ctx.profile, project=project_name(ctx),
                          **values)
    except OSError as e:
        ctx.ui.notice(f"warning: the history of the boards cannot be written ({e.strerror}): {event} of {board} is not "
                      "in it")
        ctx.log.warning("board history not written: %s", e.strerror)


@contextmanager
def use(ctx, event, target, **values):
    """Around what works with the board of a pick.Target: written down when it ends, with how long it took. What is
    put in the dictionary given (result, exit_code) goes with it; an error is a failed one. A board that is not in the
    collection has no name, so no history."""
    if target is None or target.board is None:
        yield {"result": "failed"}
        return
    with _timed(ctx, event, target.board.name, role=target.role, **values) as outcome:
        yield outcome


@contextmanager
def built(ctx, board, **values):
    """Around a run that keeps a build for the board of the collection called board (--for, in the TUI the board
    highlighted) and does not work on it: written down as built, as use does. board None: nothing."""
    if board is None:
        yield {"result": "failed"}
        return
    with _timed(ctx, "built", board, **values) as outcome:
        yield outcome


@contextmanager
def _timed(ctx, event, board, **values):
    """An event of board written down when what it is around ends, with how long it took and its outcome."""
    outcome = {"result": "failed"}
    began, clock = journal.now(), time.monotonic()
    try:
        yield outcome
    finally:
        add(ctx, event, board, time=began, seconds=round(time.monotonic() - clock), **values, **outcome)


def _read(ctx):
    try:
        events, wrong = board_history.read(ctx.history_folder)
    except OSError as e:
        raise FamiliarError(f"the history of the boards cannot be read ({e.strerror}): "
                            f"{board_history.path(ctx.history_folder)}") from None
    return events, wrong


def show(ctx, name=None, last=LAST, this_project=False):
    """The events, the newest first: of the board name (its whole life, in every profile), or of every board; last:
    this many at most (None: all); this_project: only those of the project of this run."""
    if this_project:
        need_project(ctx)
    if last is not None and last < 1:
        raise UsageError("--last must be a positive number, e.g. 50")
    events, wrong = _read(ctx)
    if wrong:
        ctx.ui.notice(f"warning: {wrong} line(s) of {board_history.path(ctx.history_folder)} are not understood and "
                      "not shown")
    found = board_history.of_board(events, name) if name else events[::-1]
    if name and not found and name not in inventory.load():
        raise UsageError(f"no board '{name}' in the collection, nor in the history; see: familiar board list --all")
    if this_project:
        found = [event for event in found if event["project"] == project_name(ctx)]
    return found[:last]


def latest(ctx, names):
    """{board: (its last run, when it was used last)}: the event or None, the time or None. For the list of boards: a
    history that cannot be read is an empty one there."""
    try:
        events, _ = board_history.read(ctx.history_folder)
    except OSError:
        events = []
    found = {}
    for name in names:
        own = board_history.of_board(events, name)
        used = next((e for e in own if e["event"] in board_history.USES), None)
        found[name] = (next((e for e in own if e["event"] == "run"), None), used and used["time"])
    return found


def builds_of(ctx, name):
    """The IDs of the builds the board name has to do with: kept by a run on it or for it (built), or flashed on it
    from the archive. For the panel Builds: a history that cannot be read is an empty one there."""
    try:
        events, _ = board_history.read(ctx.history_folder)
    except OSError:
        events = []
    return {e[key] for e in board_history.of_board(events, name) if e["event"] in ("run", "built")
            for key in ("build", "kept") if e[key]}


def time_text(text):
    """The time of an event in the time of this computer."""
    return datetime.fromisoformat(text).astimezone().strftime("%Y-%m-%d %H:%M")


def short_time_text(text):
    """time_text without the year, "12-19 01:04": for a column that has little room."""
    return time_text(text)[5:]


def run_text(run):
    """"flash blinky", with the result when it was not ok: the last_run of a board."""
    return " ".join(part for part in (run["command"], run["variant"]) if part) + (
        "" if run["result"] == "ok" else f" ({run['result']})")


def what(event):
    """What was done, in a few words."""
    if event["event"] in ("run", "built"):
        text = " ".join(part for part in (event["command"], event["variant"]) if part)
        text += " for the board" if event["event"] == "built" else ""
        text += f", build {event['build']}" if event["build"] else ""
        return text + (f", kept {event['kept']}" if event["kept"] else "")
    if event["event"] == "renamed":
        return f"renamed from {event['old_name']}"
    if event["event"] == "role":
        extra = "".join(f" +{role}" for role in (event["extra_roles"] or "").split(",") if role)
        return f"role {event['role']}{extra}" if event["role"] else "role cleared"
    return event["event"]


def where(event, with_project=True):
    """The pipeline, the project and the profile it was done in."""
    parts = [f"pipeline {event['pipeline']}"] if event["pipeline"] else []
    if event["project"] and with_project:
        parts.append(event["project"])
    return ", ".join(parts + [f"profile {event['profile']}"])


def lines(events, with_board):
    """The events as lines to read, in columns; with_board: their boards too."""
    rows = [[time_text(e["time"])] + ([e["board"]] if with_board else []) + [what(e), e["result"] or "", where(e)]
            for e in events]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))] if rows else []
    return ["  ".join(f"{cell:<{width}}" for cell, width in zip(row, widths)).rstrip() for row in rows]
