# SPDX-License-Identifier: Apache-2.0
"""The library (actions.act_library): its window, with the boards and the modules in a tab each and one search for both,
and what is said of one of them."""

from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import Button, Input, OptionList, Static, TabbedContent, TabPane
from textual.widgets.option_list import Option

from ... import actions
from ..info import InfoScreen, Row, Section, tilde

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


class LibraryScreen(InfoScreen):
    """The library. What is typed goes to the search, always: it leaves the rows with that text in both tabs. Up and
    Down choose a row, Left and Right the tab; Enter or a click calls opened(kind, row): its window comes over this
    one. data: from actions.act_library.show."""

    # before the search, which would move its cursor
    BINDINGS = [Binding("left", "sideways(-1)", "Tab before", priority=True),
                Binding("right", "sideways(1)", "Next tab", priority=True)]
    DEFAULT_CSS = """
    LibraryScreen OptionList { border: none; padding: 0; background: $surface; }
    """
    FRAME = InfoScreen.FRAME + 3  # the search
    FIRST = "Input"

    def __init__(self, data, opened):
        super().__init__("library", ())
        self.tabs = True
        self.data, self.opened = data, opened

    def compose(self):
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Input(placeholder="type to search: a name, a type, a role, a project")
            with TabbedContent():
                for kind in KINDS:
                    with TabPane(kind.capitalize(), id=kind):
                        found = OptionList(id=f"{kind}-list")
                        found.can_focus = False  # the search keeps the focus
                        yield found
                if self.data["problems"]:
                    with TabPane(f"Warnings ({len(self.data['problems'])})", id="warnings"):
                        with VerticalScroll(can_focus=False):
                            for problem in self.data["problems"]:
                                yield Static(tilde(problem), classes="warning", markup=False)
            yield Horizontal(Button("Close", id="close"), classes="buttons")

    def on_mount(self):  # the one of InfoScreen is called too: the focus
        self._search("")

    def _search(self, text):
        """The rows with text in what is shown of them; the titles of the tabs say how many."""
        text = text.strip().casefold()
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
        self._search(event.value)

    def fit(self, height):
        super().fit(height)
        most = max(len(self.data[kind]) for kind in KINDS)
        for shown in self.query(OptionList):  # the same height for both, and while the search leaves fewer rows
            shown.styles.height = max(3, min(most, shown.styles.max_height.value))

    def _list(self):
        """The list of the tab shown, or None in the tab of the warnings."""
        kind = self.query_one(TabbedContent).active
        return self.query_one(f"#{kind}-list", OptionList) if kind in KINDS else None

    def action_scroll(self, lines):
        shown = self._list()
        if shown is None:
            super().action_scroll(lines)
        elif shown.highlighted is not None:
            shown.highlighted = min(max(shown.highlighted + lines, 0), shown.option_count - 1)

    def on_input_submitted(self, event):
        shown = self._list()
        if shown is not None and shown.highlighted is not None:
            shown.action_select()

    def on_option_list_option_selected(self, event):
        if self.is_active:  # a double click comes twice: one window
            kind = event.option_list.id.removesuffix("-list")
            self.opened(kind, self.data[kind][int(event.option.id)])
