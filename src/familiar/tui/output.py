# SPDX-License-Identifier: Apache-2.0
"""The output of a run in a tab: the lines of the programs as they come (with their colours), and lines of familiar.

The runner writes from its own thread: TabOutput moves every line to the app thread. The tab keeps the last
MAX_LINES lines; the whole output is in the file of a save.
"""

from rich.text import Text
from textual.widgets import RichLog, TabPane

MAX_LINES = 10_000


class OutputPane(TabPane):
    """A tab with the output of one run; title: what runs, mark: how it is now."""

    MARKS = {"running": "…", "ok": "✓", "failed": "✗", "stopped": "■", "interrupted": "■", "error": "✗"}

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

    def _write(self, text):
        try:
            self.app.call_from_thread(self.log.write, text)
        except RuntimeError:  # the app is closing
            pass

    def write(self, data):
        self._write(Text.from_ansi(data.decode(errors="replace").rstrip("\r\n")))
        return len(data)

    def flush(self):
        pass

    def line(self, text):
        """A line of plain text, as a program would write it."""
        self._write(Text(text))

    def note(self, text):
        """A line of familiar (not of a program): what it does, how a run ended."""
        self._write(Text(text, style="bold"))
