# SPDX-License-Identifier: Apache-2.0
"""The history of the boards: what was done with each, when, and how it ended. One file for every profile, as the
collection of boards is one: board-history.jsonl in [history] folder of the user configuration, or in the data folder
(~/.local/share/familiar); readable only by the user.

One event in a line, as JSON. Lines are only added, never changed, so the file can be loaded into a database as it is,
also twice (id):

    schema       1, the version of this format
    id           of the event, unique
    time         when it began, UTC, ISO 8601
    event        run, monitor, identify, added, renamed, removed, role
    board        its name then (renamed: the new one)
    old_name     renamed: the name before
    profile      the profile it was done in
    project      the name of the project, null without one
    command      run: the command of the project, and its variant
    variant
    pipeline     the pipeline that ran it, null: none
    role         run, monitor: the role the board worked in; role: its role now, null: none
    extra_roles  role: its extra roles now, with commas between them
    result       run, monitor, identify: ok, failed, stopped (the time was up), interrupted, disconnected
    exit_code    run, identify: of the program, null: none
    seconds      run, monitor, identify: how long it took

Every field is in every line, null when it says nothing. Never here: identifiers, notes, arguments after --, paths.
familiar knows what it ran, not what is on a board now: another tool may have flashed it since.
"""

import json
import os
import uuid
from datetime import datetime, timezone

from . import paths

SCHEMA = 1
FILE = "board-history.jsonl"
FIELDS = ("schema", "id", "time", "event", "board", "old_name", "profile", "project", "command", "variant", "pipeline",
          "role", "extra_roles", "result", "exit_code", "seconds")
USES = ("run", "monitor", "identify")  # the events that work with the board itself

_read = (None, [], 0)  # the file as it was read last: (its state, events, lines not understood)


def path(folder=None):
    """The file; folder: [history] folder, None: the data folder."""
    return (folder or paths.data_dir()) / FILE


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add(event, board, folder=None, **values):
    """Add one event; OSError when the file cannot be written."""
    unknown = set(values) - set(FIELDS)
    if unknown:
        raise TypeError(f"no such field: {', '.join(sorted(unknown))}")
    row = dict.fromkeys(FIELDS) | {"time": now()} | values | {
        "schema": SCHEMA, "id": str(uuid.uuid4()), "event": event, "board": board}
    file = path(folder)
    paths.private_dir(file.parent)
    fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(row, ensure_ascii=False) + "\n").encode())  # one write: lines never mix
    finally:
        os.close(fd)


def _event(line):
    """The event of a line, or None when it is not one this familiar understands."""
    try:
        row = json.loads(line)
        if row["schema"] != SCHEMA or not all(isinstance(row[key], str) for key in ("event", "board", "time")):
            return None
        datetime.fromisoformat(row["time"])
    except (ValueError, TypeError, KeyError):
        return None
    return {key: row.get(key) for key in FIELDS}


def read(folder=None):
    """(events, the oldest first; how many lines were not understood). Read again only when the file has changed: the
    TUI asks every few seconds."""
    global _read
    file = path(folder)
    try:
        stat = file.stat()
        state = (str(file), stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if _read[0] != state:
            lines = [line for line in file.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
            events = [event for event in map(_event, lines) if event]
            _read = (state, events, len(lines) - len(events))
    except FileNotFoundError:
        return [], 0
    return _read[1], _read[2]


def of_board(events, name):
    """The events of the board called name now, the newest first: also those under its names before, but not those of
    another board that had the name before this one was added."""
    found = []
    for event in reversed(events):
        if event["event"] == "renamed" and event["old_name"] == name:
            break  # an earlier board of this name, called otherwise since
        if event["board"] != name:
            continue
        if event["event"] == "removed" and found:
            break  # an earlier board of this name
        found.append(event)
        if event["event"] == "added":
            break
        if event["event"] == "renamed":
            name = event["old_name"]
    return found
