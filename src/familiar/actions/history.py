# SPDX-License-Identifier: Apache-2.0
"""familiar board history: what was done with the boards (familiar.history), written down by the other actions."""

import time
from contextlib import contextmanager
from datetime import datetime

from .. import boards, history
from ..errors import FamiliarError, UsageError

LAST = 20  # how many events are shown when nothing else is said


def add(ctx, event, board, **values):
    """Write an event down. The history never stops the work: when it cannot be written, a warning."""
    card = ctx.project.card if ctx.project else None
    project = (card.name or ctx.project.folder.name) if card else None
    try:
        history.add(event, board, profile=ctx.profile, project=project, **values)
    except OSError as e:
        ctx.ui.notice(f"warning: the history of the boards cannot be written ({e.strerror}): {event} of {board} is not "
                      "in it")
        ctx.log.warning("board history not written: %s", e.strerror)


@contextmanager
def use(ctx, event, target, **values):
    """Around what works with the board of a pick.Target: written down when it ends, with how long it took. What is
    put in the dictionary given (result, exit_code) goes with it; an error is a failed one. A board that is not in the
    collection has no name, so no history."""
    outcome = {"result": "failed"}
    if target is None or target.board is None:
        yield outcome
        return
    began, clock = history.now(), time.monotonic()
    try:
        yield outcome
    finally:
        add(ctx, event, target.board.name, time=began, role=target.role, seconds=round(time.monotonic() - clock),
            **values, **outcome)


def _read(ctx):
    try:
        events, wrong = history.read()
    except OSError as e:
        raise FamiliarError(f"the history of the boards cannot be read ({e.strerror}): {history.path()}") from None
    return events, wrong


def show(ctx, name=None, last=None):
    """The events, the newest first: of the board name (its whole life, in every profile), or of every board; last:
    this many at most."""
    if last is not None and last < 1:
        raise UsageError("--last must be a positive number, e.g. 50")
    events, wrong = _read(ctx)
    if wrong:
        ctx.ui.notice(f"warning: {wrong} line(s) of {history.path()} are not understood and not shown")
    found = history.of_board(events, name) if name else events[::-1]
    if name and not found and name not in boards.load():
        raise UsageError(f"no board '{name}' in the collection, nor in the history; see: familiar board list --all")
    return found[:last or LAST]


def latest(ctx, names):
    """{board: (its last run, when it was used last)}: the event or None, the time or None. For the list of boards: a
    history that cannot be read is an empty one there."""
    try:
        events, _ = history.read()
    except OSError:
        events = []
    found = {}
    for name in names:
        own = history.of_board(events, name)
        used = next((e for e in own if e["event"] in history.USES), None)
        found[name] = (next((e for e in own if e["event"] == "run"), None), used and used["time"])
    return found


def time_text(text):
    """The time of an event in the time of this computer."""
    return datetime.fromisoformat(text).astimezone().strftime("%Y-%m-%d %H:%M")


def what(event):
    """What was done, in a few words."""
    if event["event"] == "run":
        return " ".join(part for part in (event["command"], event["variant"]) if part)
    if event["event"] == "renamed":
        return f"renamed from {event['old_name']}"
    if event["event"] == "role":
        extra = "".join(f" +{role}" for role in (event["extra_roles"] or "").split(",") if role)
        return f"role {event['role']}{extra}" if event["role"] else "role cleared"
    return event["event"]


def where(event):
    """The pipeline, the project and the profile it was done in."""
    parts = [f"pipeline {event['pipeline']}"] if event["pipeline"] else []
    return ", ".join(parts + ([event["project"]] if event["project"] else []) + [f"profile {event['profile']}"])


def lines(events, with_board):
    """The events as lines to read, in columns; with_board: their boards too."""
    rows = [[time_text(e["time"])] + ([e["board"]] if with_board else []) + [what(e), e["result"] or "", where(e)]
            for e in events]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))] if rows else []
    return ["  ".join(f"{cell:<{width}}" for cell, width in zip(row, widths)).rstrip() for row in rows]
