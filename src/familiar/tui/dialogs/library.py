# SPDX-License-Identifier: Apache-2.0
"""The library (actions.act_library): its view, in a window or in a tab of its own, with the boards and the modules in a
tab each and one search for both, and what is said of one of them."""

from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import Input, OptionList, Static, TabbedContent, TabPane, Tabs
from textual.widgets.option_list import Option

from ... import actions
from ..info import InfoScreen, Row, Section, tilde
from ..view import View

KINDS = ("boards", "modules")
NONE = {"boards": "no boards in your collection: add one in the panel Boards (a)",
        "modules": "no modules: they are the parts of [[devices]] in the configuration of a project"}


def board_sections(row):
    """One board, as actions.act_library.show gives it."""
    run = row["last_run"]
    roles = tuple(Row(f"profile {r['profile']}", actions.act_library.role_text(r),
                      f"project {r['project']}" if r["project"] else None, "name") for r in row["roles"])
    return [
        Section("BOARD", (
            Row("type", row["type"]), Row("note", row["note"]),
            Row("last used", actions.act_history.time_text(row["last_used"]) if row["last_used"] else None),
            Row("last run", f"{actions.act_history.time_text(run['time'])}  {actions.act_history.run_text(run)}"
                if run else None))),
        Section("ROLES", roles or ("none in any profile",))]


def module_sections(row):
    """One module: the devices it is in, under each project."""
    def device(d):
        about = [f"{key}: {d[key]}" for key in ("board", "docs", "wiring") if d[key]]
        about += [f"warning: {d['docs_problem']}"] if d["docs_problem"] else []
        return Row(d["name"], d["help"], "\n".join(about) or None, "name")

    return [Section(entry["project"], (tilde(entry["file"]), *(device(d) for d in entry["devices"])))
            for entry in row["projects"]]


class LibraryView(View):
    """The library: the boards and the modules in a tab each, and Warnings when a file cannot be read. / goes to the
    search: it leaves the rows with that text in both tabs. Up and Down choose a row, Left and Right the tab; Enter or
    a click calls opened(kind, row): its window comes over this view. data: from actions.act_library.show. In its
    window (LibraryScreen) or in a tab of its own, as the view Builds."""

    BINDINGS = [("slash", "search", "Search"), ("up", "scroll(-1)", "Up"), ("down", "scroll(1)", "Down"),
                ("pageup", "scroll(-10)", "Page up"), ("pagedown", "scroll(10)", "Page down"),
                ("left", "sideways(-1)", "Tab before"), ("right", "sideways(1)", "Next tab")]
    DEFAULT_CSS = """
    LibraryView OptionList { border: none; padding: 0; background: $surface; }
    LibraryView TabbedContent, LibraryView ContentSwitcher, LibraryView TabPane, LibraryView VerticalScroll {
        height: auto; }
    LibraryView.in-tab TabbedContent, LibraryView.in-tab ContentSwitcher, LibraryView.in-tab TabPane { height: 1fr; }
    LibraryView.in-tab OptionList, LibraryView.in-tab VerticalScroll { height: 1fr; }
    LibraryView .warning { color: $text-warning; }
    """

    def __init__(self, data, opened):
        super().__init__("library", "library")
        self.data, self.opened = data, opened

    def compose(self):
        yield Static(self.title_text, classes="title", markup=False)
        yield self.bar(Input(placeholder="/ search: a name, a type, a role, a project", id="search", compact=True))
        with TabbedContent():
            for kind in KINDS:
                with TabPane(kind.capitalize(), id=kind):
                    yield OptionList(id=f"{kind}-list")
            if self.data["problems"]:
                with TabPane(f"Warnings ({len(self.data['problems'])})", id="warnings"):
                    with VerticalScroll(can_focus=False):
                        for problem in self.data["problems"]:
                            yield Static(tilde(problem), classes="warning", markup=False)

    def on_mount(self):
        for tabs in self.query(Tabs):
            tabs.can_focus = False  # Left and Right work from the lists
        self._search()

    def focus_first(self):
        shown = self._list()
        (shown if shown is not None else self.query_one("#close")).focus()

    def _search(self):
        """The rows with the text of the search in what is shown of them; the titles of the tabs say how many."""
        text = self.query_one("#search", Input).value.strip().casefold()
        for kind in KINDS:
            rows = actions.act_library.rows(self.data[kind], kind)
            width = max((len(name) for name, _ in rows), default=0)
            found = [(i, f"{name:<{width}}  {about}".rstrip()) for i, (name, about) in enumerate(rows)
                     if text in f"{name}\n{about}".casefold()]
            shown = self.query_one(f"#{kind}-list", OptionList)
            shown.clear_options()
            shown.add_options([Option(Content(line), id=str(i)) for i, line in found]  # a name may hold [ ]
                              or [Option(Content("nothing found" if rows else NONE[kind]), disabled=True)])
            shown.highlighted = 0 if found else None
            self.query_one(TabbedContent).get_tab(kind).label = f"{kind.capitalize()} ({len(found)})"

    def on_input_changed(self, event):
        self._search()

    def on_input_submitted(self, event):  # Enter in the search: back to the list
        self.focus_first()

    def action_search(self):
        self.query_one("#search", Input).focus()

    def on_tabbed_content_tab_activated(self, event):
        if not isinstance(self.screen.focused, Input):
            self.focus_first()

    def _list(self):
        """The list of the tab shown, or None in the tab of the warnings."""
        kind = self.query_one(TabbedContent).active
        return self.query_one(f"#{kind}-list", OptionList) if kind in KINDS else None

    def action_scroll(self, lines):  # from the search too: the list of the tab shown
        shown = self._list()
        if shown is None:
            for text in self.query(VerticalScroll):
                if text.is_on_screen:
                    text.scroll_relative(y=lines, animate=False)
        elif shown.highlighted is not None:
            shown.highlighted = min(max(shown.highlighted + lines, 0), shown.option_count - 1)

    def action_sideways(self, step):
        for tabs in self.query(Tabs):
            tabs.action_next_tab() if step > 0 else tabs.action_previous_tab()

    def on_option_list_option_selected(self, event):
        if self.screen.is_active:  # a double click comes twice: one window
            kind = event.option_list.id.removesuffix("-list")
            self.opened(kind, self.data[kind][int(event.option.id)])


class LibraryScreen(InfoScreen):
    """The window of LibraryView (its keys and its parts are there, its Bar too); view: the LibraryView."""

    FIRST = "#boards-list"

    def __init__(self, view):
        super().__init__(view.title_text, (), view=view.view_name)  # the Bar: in the view
        self.tabs = True
        self.view_widget = view

    def compose(self):
        with Vertical():
            yield self.view_widget

    def fit(self, height):
        super().fit(height)
        most = max(len(self.view_widget.data[kind]) for kind in KINDS)
        for shown in self.query(OptionList):  # the same height for both, and while the search leaves fewer rows
            shown.styles.height = max(3, min(most, shown.styles.max_height.value))
