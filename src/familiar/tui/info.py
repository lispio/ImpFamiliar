# SPDX-License-Identifier: Apache-2.0
"""The dialog that shows information: names and values in two columns, in sections one under another, or each section
in a tab of its own when there is a lot of them. The sections are drawn by InfoBody, a widget of their own, so a view
in a tab of the TUI can show them too."""

import re
from pathlib import Path
from typing import NamedTuple

from textual.app import ComposeResult
from textual.containers import Horizontal, HorizontalScroll, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import Button, Checkbox, Static, TabbedContent, TabPane, Tabs

from .window import Window


class Row(NamedTuple):
    """A name and its value; hint: what is under the value; kind: the colour of the name (ok, warning, problem, or
    name: it is what the row is about, e.g. a role or a key)."""

    label: str
    value: object  # None: shown as -
    hint: str | None = None
    kind: str | None = None


class Drawing(NamedTuple):
    """Lines that must not be broken (a drawing made of characters): a wide one scrolls sideways."""

    text: str


class Section(NamedTuple):
    """Rows under a title; in a window with tabs the title is the one of the tab."""

    title: str
    rows: tuple  # of Row, of Drawing, or of str: text as it is


def tilde(text):
    """text with the home folder in its paths as ~, to see the end of a path, which matters."""
    home = str(Path.home())
    if home == "/":
        return str(text)
    return re.sub(rf"(?<![\w/.~-]){re.escape(home)}(?![\w.-])", "~", str(text))


IN_TAB = "always open in a new tab"  # the box of a view, in its window and in its tab (familiar.tui.view)

# how the rows of sections look, in the window and in the widget of its sections: {0} is the name of either
_ROWS_CSS = """
{0} VerticalScroll, {0} TabbedContent, {0} ContentSwitcher {{ height: auto; }}
{0} TabPane {{ height: auto; padding: 1 0 0 0; }}
{0} .section {{ text-style: bold; color: $text-accent; }}
{0} .later {{ margin-top: 1; }}
{0} .row {{ height: auto; }}
{0} HorizontalScroll {{ height: auto; }}
{0} .drawing {{ width: auto; text-wrap: nowrap; }}
{0} .under {{ padding-left: 2; }}
{0} .label {{ color: $text-muted; }}
{0} .value {{ width: 1fr; }}
{0} .hint {{ color: $text-muted; }}
{0} .ok {{ color: $text-success; }}
{0} .warning {{ color: $text-warning; }}
{0} .problem {{ color: $text-error; }}
{0} .name {{ color: $text-accent; }}
"""


def sections_of(body):
    """The body of a window as Sections: one without a title when it is rows."""
    body = list(body)
    return body if body and isinstance(body[0], Section) else [Section("", tuple(body))]


def value_text(row):
    return "-" if row.value is None else tilde(row.value)


def lines_of(sections, end=None):
    """What sections say, and the end under them, as text (for the tests)."""
    found = []
    for row in (row for section in sections for row in section.rows):
        if isinstance(row, str):
            found.append(row)
            continue
        if isinstance(row, Drawing):
            found.extend(row.text.split("\n"))
            continue
        found.append(f"{row.label}: {value_text(row)}")
        if row.hint:
            found.extend(tilde(row.hint).split("\n"))
    return found + ([end[0]] if end else [])


class InfoBody(Vertical):
    """Sections one under another, or each in a tab of its own (tabs); what does not fit scrolls. A window or a
    view made from it may draw the rows of a section in its own way (_rows, ProjectScreen)."""

    DEFAULT_CSS = "InfoBody { height: auto; }\n" + _ROWS_CSS.format("InfoBody")

    def __init__(self, sections, tabs):
        super().__init__()
        self.sections, self.tabs = sections, tabs

    def compose(self) -> ComposeResult:
        if self.tabs:
            with TabbedContent():
                for section in self.sections:
                    with TabPane(Content(section.title)):  # a name: it may hold [ ]
                        with VerticalScroll(can_focus=False):
                            yield from self._rows(section)
        else:
            yield VerticalScroll(*self._all_rows(), can_focus=False)

    def _all_rows(self):
        """Every section under its title."""
        for i, section in enumerate(self.sections):
            if section.title:
                yield Static(section.title, classes="section later" if i else "section", markup=False)
            yield from self._rows(section)

    async def show(self, sections):
        """Other sections (not with tabs)."""
        self.sections = sections
        text = self.query_one(VerticalScroll)
        await text.remove_children()
        await text.mount(*self._all_rows())

    def _rows(self, section):
        """The rows of a section; the values of all of them start in one column (with tabs: of the tab)."""
        together = [section] if self.tabs else self.sections
        width = 2 + max((len(row.label) for s in together for row in s.rows if isinstance(row, Row)), default=0)
        under = " under" if section.title and not self.tabs else ""
        for row in section.rows:
            if isinstance(row, str):
                yield Static(row, classes=under, markup=False)  # paths may hold [ ]: no markup
                continue
            if isinstance(row, Drawing):
                yield HorizontalScroll(Static(row.text, classes="drawing", markup=False), classes=under,
                                       can_focus=False)
                continue
            label = Static(row.label, classes=f"label {row.kind or ''}", markup=False)
            label.styles.width = width
            value = [Static(value_text(row), markup=False)]
            if row.hint:
                value.append(Static(tilde(row.hint), classes="hint", markup=False))
            yield Horizontal(label, Vertical(*value, classes="value row"), classes="row" + under)


class InfoScreen(Window):
    """A title and lines of text, or Sections; end: (text, kind), the result, always in sight under them. tabs: each
    section in a tab (Left, Right, a click). Closed with Close, Esc or Enter; what does not fit scrolls (Left, Right
    for a Drawing in a window without tabs).
    For a window made from it: button_rows and pressed (buttons of its own, BoardScreen), FIRST and fit (another focus,
    another height, LibraryScreen), BODY (the widget of its sections, ProjectScreen).
    view: the name of the view it shows (familiar.tui.view): it has the box "always open in a new tab"."""

    BINDINGS = [("escape", "dismiss", "Close"), ("up", "scroll(-1)", "Up"), ("down", "scroll(1)", "Down"),
                ("pageup", "scroll(-10)", "Page up"), ("pagedown", "scroll(10)", "Page down"),
                ("left", "sideways(-1)", "Left"), ("right", "sideways(1)", "Right")]
    DEFAULT_CSS = """
    InfoScreen { align: center middle; }
    InfoScreen > Vertical { width: 100; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                            background: $surface; }
    InfoScreen .title { text-style: bold; margin-bottom: 1; }
    InfoScreen .end { margin-top: 1; }
    InfoScreen .buttons { height: auto; margin-top: 1; }
    InfoScreen Button { margin-right: 1; min-width: 0; }  /* as wide as its label */
    """ + _ROWS_CSS.format("InfoScreen")  # also for the windows made from it that draw their own rows
    # lines of the window that are not its text: the border and the title; the end; the tabs; a row of buttons; the
    # box "always open in a new tab"
    FRAME, END, TABS, BUTTONS, IN_TAB = 6, 2, 3, 4, 3
    FIRST = "#close"  # what has the focus when the window opens
    BODY = InfoBody  # the widget of the sections

    def __init__(self, title, body, end=None, tabs=False, view=None):
        super().__init__()
        self.title_text, self.end, self.view_name = title, end, view
        self.sections = sections_of(body)
        self.tabs = tabs and len(self.sections) > 1

    @property
    def lines(self):
        """What the window says, as text (for the tests)."""
        return lines_of(self.sections, self.end)

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield self.BODY(self.sections, self.tabs)
            if self.end:
                text, kind = self.end
                yield Static(text, classes=f"end {kind}", markup=False)
            if self.view_name:
                yield Checkbox(IN_TAB, self.view_name in self.app.views_in_tab, id="in-tab")
            for buttons in self.button_rows():
                yield Horizontal(*(Button(label, id=button_id) for button_id, label in buttons), classes="buttons")

    def button_rows(self):
        """The rows of buttons, each a list of (id, label); one of them is close."""
        return [[("close", "Close")]]

    async def pressed(self, button_id):
        """A button is pressed."""
        self.dismiss(None)

    async def show(self, body):
        """Another body in this window (not one with tabs)."""
        self.sections = sections_of(body)
        await self.query_one(InfoBody).show(self.sections)

    def on_mount(self):
        for tabs in self.query(Tabs):
            tabs.can_focus = False  # Left and Right work from Close, and Enter always closes
        self.query_one(self.FIRST).focus()

    def on_resize(self, event):  # not for a subclass: Textual would call both; fit is
        self.fit(event.size.height)

    def fit(self, height):
        """The text as high as the window of height lines leaves place for."""
        around = (self.FRAME + (self.END if self.end else 0) + (self.TABS if self.tabs else 0)
                  + self.BUTTONS * len(self.button_rows()) + (self.IN_TAB if self.view_name else 0))
        for text in self.query("VerticalScroll, OptionList"):
            text.styles.max_height = max(3, height - around)

    def action_scroll(self, lines):
        for text in self.query(VerticalScroll):
            if text.is_on_screen:
                text.scroll_relative(y=lines, animate=False)

    def action_sideways(self, step):
        """The next tab or the one before; without tabs: a wide drawing."""
        for tabs in self.query(Tabs):
            tabs.action_next_tab() if step > 0 else tabs.action_previous_tab()
        if not self.tabs:
            for drawing in self.query(HorizontalScroll):
                drawing.scroll_relative(x=10 * step, animate=False)

    async def on_button_pressed(self, event):  # not for a subclass: Textual would call both; pressed is
        await self.pressed(event.button.id)

    def on_checkbox_changed(self, event):
        if event.checkbox.id == "in-tab":
            self.app.keep_view_in_tab(self.view_name, event.value)
