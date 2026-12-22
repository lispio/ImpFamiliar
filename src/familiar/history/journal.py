# SPDX-License-Identifier: Apache-2.0
"""A history in a file: one event in a line, as JSON (JSON Lines), readable only by the user.

Lines are only added, never changed, so the file can be loaded into a database as it is, also twice (every line has an
id of its own). Every field is in every line, with a plain value, null when it says nothing: a field is a column.
The files: familiar.history (the boards) and familiar.history.pipelines.
"""

import json
import os
import uuid
from datetime import datetime, timezone

from ..config import paths


def now():
    """The time of an event: UTC, ISO 8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Journal:
    """One such file. schema: the version of its format; fields: all of them; texts: the ones that are never null."""

    def __init__(self, file, schema, fields, texts):
        self.file, self.schema, self.fields, self.texts = file, schema, fields, texts
        self._last = (None, [], 0)  # the file as it was read last: (its state, events, lines not understood)

    def path(self, folder=None):
        """The file; folder: [history] folder, None: the data folder."""
        return (folder or paths.data_dir()) / self.file

    def add(self, rows, folder=None):
        """Add events, all of them or none; OSError when the file cannot be written."""
        lines = []
        for row in rows:
            unknown = set(row) - set(self.fields)
            if unknown:
                raise TypeError(f"no such field: {', '.join(sorted(unknown))}")
            full = dict.fromkeys(self.fields) | {"time": now()} | row | {
                "schema": self.schema, "id": str(uuid.uuid4())}
            lines.append(json.dumps(full, ensure_ascii=False) + "\n")
        file = self.path(folder)
        paths.private_dir(file.parent)
        fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, "".join(lines).encode())  # one write: lines of two programs never mix
        finally:
            os.close(fd)

    def _event(self, line):
        """The event of a line, or None when it is not one this familiar understands."""
        try:
            row = json.loads(line)
            if row["schema"] != self.schema or not all(isinstance(row[key], str) for key in self.texts):
                return None
            datetime.fromisoformat(row["time"])
        except (ValueError, TypeError, KeyError):
            return None
        return {key: row.get(key) for key in self.fields}

    def read(self, folder=None):
        """(events, the oldest first; how many lines were not understood). Read again only when the file has changed:
        the TUI asks every few seconds."""
        file = self.path(folder)
        try:
            stat = file.stat()
            state = (str(file), stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if self._last[0] != state:
                text = file.read_text(encoding="utf-8", errors="replace")
                lines = [line for line in text.splitlines() if line.strip()]
                events = [event for event in map(self._event, lines) if event]
                self._last = (state, events, len(lines) - len(events))
        except FileNotFoundError:
            return [], 0
        return self._last[1], self._last[2]
