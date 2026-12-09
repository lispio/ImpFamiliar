# SPDX-License-Identifier: Apache-2.0
"""The output of a run or a monitor in a tab: the lines as they come (with their colours), and lines of familiar.

The runner and the monitor write from their own thread: TabOutput makes whole lines of what comes (the monitor reads
pieces that may cut a line, or a letter) and moves every line to the app thread. A line without its end yet is
shown when it ends, or at the end. The tab keeps the last MAX_LINES lines; the whole output is in the file of a save.
"""

from rich.text import Text
from textual.widgets import RichLog, TabPane

MAX_LINES = 10_000


class OutputPane(TabPane):
    """A tab with the output of one run; title: what runs, mark: how it is now."""

    MARKS = {"running": "…", "ok": "✓", "failed": "✗", "stopped": "■", "interrupted": "■", "error": "✗",
             "disconnected": "✗"}

    def __init__(self, title, id):
        super().__init__(f"{self.MARKS['running']} {title}", id=id)
        self.title_text, self.state = title, "running"

    def compose(self):
        yield RichLog(max_lines=MAX_LINES, wrap=False, markup=False, highlight=False)

    def lines(self):
        """The lines in the tab, as text (for the tests)."""
        return [strip.text for strip in self.query_one(RichLog).lines]


class TabOutput:
    """A binary stream for the runner, written from its thread: every line goes to the RichLog of the pane."""

    def __init__(self, app, pane):
        self.app, self.pane = app, pane
        self.log = pane.query_one(RichLog)  # made on the app thread: the runner's thread does not query the DOM
        self.pending = b""  # the start of a line whose end has not come yet

    def _write(self, text):
        try:
            self.app.call_from_thread(self.log.write, text)
        except RuntimeError:  # the app is closing
            pass

    def _show(self, line):
        self._write(Text.from_ansi(line.decode(errors="replace").rstrip("\r")))

    def write(self, data):
        self.pending += data
        *lines, self.pending = self.pending.split(b"\n")
        for line in lines:
            self._show(line)
        return len(data)

    def close(self):
        """The end: a line without its end is shown as it is."""
        if self.pending:
            self._show(self.pending)
            self.pending = b""

    def flush(self):
        pass

    def line(self, text):
        """A line of plain text, as a program would write it."""
        self.close()
        self._write(Text(text))

    def note(self, text):
        """A line of familiar (not of a program): what it does, how a run ended."""
        self.close()
        self._write(Text(text, style="bold"))
