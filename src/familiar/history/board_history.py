# SPDX-License-Identifier: Apache-2.0
"""The history of the boards: what was done with each, when, and how it ended. One file for every profile, as the
collection of boards is one: board-history.jsonl in [history] folder of the user configuration, or in the data folder
(~/.local/share/familiar); readable only by the user.

One event in a line, as JSON (familiar.history.journal):

    schema       1, the version of this format
    id           of the event, unique
    time         when it began, UTC, ISO 8601
    event        run, monitor, identify, added, renamed, removed, role; built: a run that kept a build for the
                 board without working on it (familiar run --for)
    board        its name then (renamed: the new one)
    old_name     renamed: the name before
    profile      the profile it was done in
    project      the name of the project, null without one
    command      run, built: the command of the project, and its variant
    variant
    build        run: the ID of the build of the archive it flashed (familiar archive flash), null: none
    kept         run, built: the ID of the build the run kept in the archive (archive_flash, archive_info), null:
                 none
    pipeline     the pipeline that ran it, null: none
    role         run, monitor: the role the board worked in; role: its role now, null: none
    extra_roles  role: its extra roles now, with commas between them
    result       run, monitor, identify: ok, failed, stopped (the time was up), interrupted, disconnected
    exit_code    run, identify: of the program, null: none
    seconds      run, monitor, identify: how long it took

Every field is in every line, null when it says nothing (a line written before a field was added is read with it
null). Never here: identifiers, notes, arguments after --, paths.
familiar knows what it ran, not what is on a board now: another tool may have flashed it since.
"""

from .journal import Journal

FILE = "board-history.jsonl"
FIELDS = ("schema", "id", "time", "event", "board", "old_name", "profile", "project", "command", "variant", "build",
          "kept", "pipeline", "role", "extra_roles", "result", "exit_code", "seconds")
USES = ("run", "monitor", "identify")  # the events that work with the board itself
_journal = Journal(FILE, 1, FIELDS, ("event", "board", "time"))

path, read = _journal.path, _journal.read


def add(event, board, folder=None, **values):
    """Add one event; OSError when the file cannot be written."""
    _journal.add([dict(values, event=event, board=board)], folder)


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
