# SPDX-License-Identifier: Apache-2.0
"""The output of a run or a monitor: the lines as they come (with their colours), and lines of familiar.

An Output keeps the lines of one action (the last MAX_LINES) with its title and state; the view of the moment shows
it, as a tab (OutputPane) or a tile (Tile), so changing the view loses nothing. The whole output is in the file of a
save.

The runner and the monitor write from their own thread: TabOutput makes whole lines of what comes (the monitor reads
pieces that may cut a line, or a letter) and moves every line to the app thread. A line without its end yet is
shown when it ends, or at the end.
"""

from collections import deque

from rich.text import Text
from textual.containers import Vertical
from textual.content import Content
from textual.widgets import RichLog, TabPane

MAX_LINES = 10_000
MARKS = {"running": "…", "ok": "✓", "failed": "✗", "stopped": "■", "interrupted": "■", "error": "✗",
         "disconnected": "✗"}


class Output:
    """The output of one action: id, title, state, its lines, the TuiUi of the action (its stop); log: the RichLog
    that shows it now, or None."""

    def __init__(self, number, title, ui):
        self.id, self.title_text, self.ui = f"out-{number}", title, ui
        self.state = "running"
        self.texts = deque(maxlen=MAX_LINES)
        self.log = None

    @property
    def mark(self):
        """For the title of the tab or tile: a Content, as the arguments in it may hold [ ]."""
        return Content(f"{MARKS[self.state]} {self.title_text}")

    def add(self, text):
        """A line (on the app thread)."""
        self.texts.append(text)
        if self.log is not None:
            self.log.write(text)

    def lines(self):
        """The lines as text (for the tests)."""
        return [text.plain for text in self.texts]


class OutputLog(RichLog):
    """The lines of an Output: those there already, then each new one."""

    def __init__(self, output):
        super().__init__(max_lines=MAX_LINES, wrap=False, markup=False, highlight=False)
        self.output = output

    def on_mount(self):
        for text in self.output.texts:
            self.write(text)
        self.output.log = self

    def on_unmount(self):
        if self.output.log is self:
            self.output.log = None

    def on_focus(self):
        self.app.select_output(self.output)


class OutputPane(TabPane):
    """An Output as a tab."""

    def __init__(self, output):
        super().__init__(output.mark, id=output.id)
        self.output = output

    def compose(self):
        yield OutputLog(self.output)


class Tile(Vertical):
    """An Output as a tile: its mark and title on the border; a click chooses it (s and x work on it)."""

    DEFAULT_CSS = """
    Tile { border: round $primary; height: 1fr; }
    Tile.chosen { border: round $accent; }
    """

    def __init__(self, output):
        super().__init__(id=f"tile-{output.id}")
        self.output = output
        self.border_title = output.mark

    def compose(self):
        yield OutputLog(self.output)

    def on_click(self):
        self.app.select_output(self.output)


class TabOutput:
    """A binary stream for the runner or the monitor, written from its thread: every line goes to the Output."""

    def __init__(self, app, output):
        self.app, self.output = app, output
        self.pending = b""  # the start of a line whose end has not come yet

    def _write(self, text):
        self.app.from_thread(self.output.add, text)

    def _show(self, line):
        self._write(Text.from_ansi(line.decode(errors="replace").rstrip("\r")))

    def write(self, data):
        self.pending += data
        *lines, self.pending = self.pending.split(b"\n")
        for line in lines:
            self._show(line)
        return len(data)

    def flush(self):
        pass

    def close(self):
        """The end: a line without its end is shown as it is."""
        if self.pending:
            self._show(self.pending)
            self.pending = b""

    def line(self, text):
        """A line of plain text, as a program would write it."""
        self.close()
        self._write(Text(text))

    def note(self, text):
        """A line of familiar (not of a program): what it does, how a run ended."""
        self.close()
        self._write(Text(text, style="bold"))
