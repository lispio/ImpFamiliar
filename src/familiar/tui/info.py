# SPDX-License-Identifier: Apache-2.0
"""The dialog that shows information: names and values in two columns, in sections one under another, or each section
in a tab of its own when there is a lot of them."""

import re
from pathlib import Path
from typing import NamedTuple

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static, TabbedContent, TabPane, Tabs


class Row(NamedTuple):
    """A name and its value; hint: a line under the value; kind: the colour of the name (ok, warning, problem)."""

    label: str
    value: object  # None: shown as -
    hint: str | None = None
    kind: str | None = None


class Section(NamedTuple):
    title: str
    rows: tuple  # of Row, or of str: a line as it is


def tilde(text):
    """text with the home folder in its paths as ~, to see the end of a path, which matters."""
    home = str(Path.home())
    if home == "/":
        return str(text)
    return re.sub(rf"(?<![\w/.~-]){re.escape(home)}(?![\w.-])", "~", str(text))


class InfoScreen(ModalScreen):
    """A title and lines of text, or Sections; end: (text, kind), the result, always in sight under them. tabs: each
    section in a tab (Left, Right, a click). Closed with Close, Esc or Enter; what does not fit scrolls."""

    BINDINGS = [("escape", "dismiss", "Close"), ("up", "scroll(-1)", "Up"), ("down", "scroll(1)", "Down"),
                ("pageup", "scroll(-10)", "Page up"), ("pagedown", "scroll(10)", "Page down"),
                ("left", "tab(-1)", "Tab before"), ("right", "tab(1)", "Next tab")]
    DEFAULT_CSS = """
    InfoScreen { align: center middle; }
    InfoScreen > Vertical { width: 100; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                            background: $surface; }
    InfoScreen .title { text-style: bold; margin-bottom: 1; }
    InfoScreen VerticalScroll, InfoScreen TabbedContent, InfoScreen ContentSwitcher { height: auto; }
    InfoScreen TabPane { height: auto; padding: 1 0 0 0; }
    InfoScreen .section { text-style: bold; color: $text-accent; }
    InfoScreen .later { margin-top: 1; }
    InfoScreen .row { height: auto; }
    InfoScreen .under { padding-left: 2; }
    InfoScreen .label { color: $text-muted; }
    InfoScreen .value { width: 1fr; }
    InfoScreen .hint { color: $text-muted; }
    InfoScreen .ok { color: $text-success; }
    InfoScreen .warning { color: $text-warning; }
    InfoScreen .problem { color: $text-error; }
    InfoScreen .end { margin-top: 1; }
    InfoScreen Button { margin-top: 1; }
    """
    AROUND = 12  # lines of the window that are not its text: the border, the title, the end, Close
    TABS = 3  # and those of the tabs

    def __init__(self, title, body, end=None, tabs=False):
        super().__init__()
        body = list(body)
        self.title_text, self.end = title, end
        self.sections = body if body and isinstance(body[0], Section) else [Section("", tuple(body))]
        self.tabs = tabs and len(self.sections) > 1

    @property
    def lines(self):
        """What the window says, as text (for the tests)."""
        found = []
        for row in (row for section in self.sections for row in section.rows):
            if isinstance(row, str):
                found.append(row)
                continue
            found.append(f"{row.label}: {self._value(row)}")
            if row.hint:
                found.append(tilde(row.hint))
        return found + ([self.end[0]] if self.end else [])

    @staticmethod
    def _value(row):
        return "-" if row.value is None else tilde(row.value)

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            if self.tabs:
                with TabbedContent():
                    for section in self.sections:
                        with TabPane(section.title):
                            with VerticalScroll(can_focus=False):
                                yield from self._rows(section)
            else:
                with VerticalScroll(can_focus=False):
                    for i, section in enumerate(self.sections):
                        if section.title:
                            yield Static(section.title, classes="section later" if i else "section", markup=False)
                        yield from self._rows(section)
            if self.end:
                text, kind = self.end
                yield Static(text, classes=f"end {kind}", markup=False)
            yield Button("Close")

    def _rows(self, section):
        """The rows of a section; the values of the whole window start in one column."""
        width = 2 + max((len(row.label) for s in self.sections for row in s.rows if isinstance(row, Row)), default=0)
        for row in section.rows:
            if isinstance(row, str):
                yield Static(row, markup=False)  # paths may hold [ ]: no markup
                continue
            with Horizontal(classes="row under" if section.title and not self.tabs else "row"):
                label = Static(row.label, classes=f"label {row.kind or ''}", markup=False)
                label.styles.width = width
                yield label
                with Vertical(classes="value row"):
                    yield Static(self._value(row), markup=False)
                    if row.hint:
                        yield Static(tilde(row.hint), classes="hint", markup=False)

    def on_mount(self):
        for tabs in self.query(Tabs):
            tabs.can_focus = False  # Left and Right work from Close, and Enter always closes
        self.query_one(Button).focus()

    def on_resize(self, event):
        for text in self.query(VerticalScroll):
            text.styles.max_height = max(3, event.size.height - self.AROUND - (self.TABS if self.tabs else 0))

    def action_scroll(self, lines):
        for text in self.query(VerticalScroll):
            if text.is_on_screen:
                text.scroll_relative(y=lines, animate=False)

    def action_tab(self, step):
        for tabs in self.query(Tabs):
            tabs.action_next_tab() if step > 0 else tabs.action_previous_tab()

    def on_button_pressed(self, event):
        self.dismiss(None)
