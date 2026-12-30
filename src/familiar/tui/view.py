# SPDX-License-Identifier: Apache-2.0
"""A view: what a window over the panels shows, as a widget, so it can be shown in a tab of its own too ([tui]
views_in_tab; the app opens it, familiar.tui.app.tabs). View is what every view has: its name, the box "always open in
a new tab" and Close (Esc too), in the Bar on top, which close its window or its tab. InfoView: the sections of an
InfoScreen as a view."""

from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.widgets import Static, Tabs

from .info import _ROWS_CSS, Bar, InfoBody, in_tab_box, lines_of, sections_of


class View(Vertical):
    """A view; name: the one of [tui] views_in_tab (familiar.utils.context.VIEWS), title_text: its title, also the
    name of its tab. In a tab it has the class in-tab: it takes the whole place."""

    BINDINGS = [Binding("escape", "close_view", "Close")]
    DEFAULT_CSS = """
    View { height: auto; }
    View.in-tab { height: 1fr; padding: 0 1; }
    View .title { text-style: bold; margin-bottom: 1; }
    """

    def __init__(self, name, title, **kwargs):
        super().__init__(**kwargs)
        self.view_name, self.title_text = name, title

    def bar(self, *parts):
        """The Bar on top, under the title: the parts of this view (a search, boxes), the box "always open in a new
        tab" and Close."""
        return Bar(*parts, in_tab_box(self.app, self.view_name))

    def on_checkbox_changed(self, event):
        if event.checkbox.id == "in-tab":
            event.stop()
            self.app.keep_view_in_tab(self.view_name, event.value)

    async def on_button_pressed(self, event):
        if event.button.id == "close":
            event.stop()
            await self.app.close_view(self)

    async def action_close_view(self):
        await self.app.close_view(self)

    def focus_first(self):
        """The focus when its tab is shown."""
        self.query_one("#close").focus()


class InfoView(View):
    """The sections of an InfoScreen (with tabs: Left, Right) and its end, under the Bar, as a view."""

    BINDINGS = [("up", "scroll(-1)", "Up"), ("down", "scroll(1)", "Down"), ("pageup", "scroll(-10)", "Page up"),
                ("pagedown", "scroll(10)", "Page down"), ("left", "sideways(-1)", "Left"),
                ("right", "sideways(1)", "Right")]
    DEFAULT_CSS = "InfoView .end { margin-top: 1; }\n" + _ROWS_CSS.format("InfoView")

    def __init__(self, name, title, body, end=None, tabs=False):
        super().__init__(name, title)
        self.end = end
        self.sections = sections_of(body)
        self.tabs = tabs and len(self.sections) > 1

    @property
    def lines(self):
        return lines_of(self.sections, self.end)

    def compose(self):
        yield Static(self.title_text, classes="title", markup=False)
        yield self.bar()
        yield InfoBody(self.sections, self.tabs)
        if self.end:
            text, kind = self.end
            yield Static(text, classes=f"end {kind}", markup=False)

    def on_mount(self):
        for tabs in self.query(Tabs):
            tabs.can_focus = False  # Left and Right work from Close

    def action_scroll(self, lines):
        for text in self.query(VerticalScroll):
            if text.is_on_screen:
                text.scroll_relative(y=lines, animate=False)

    def action_sideways(self, step):
        for tabs in self.query(Tabs):
            tabs.action_next_tab() if step > 0 else tabs.action_previous_tab()
