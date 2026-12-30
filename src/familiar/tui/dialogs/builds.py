# SPDX-License-Identifier: Apache-2.0
"""The builds and the runs of the pipelines kept in the archive (actions.act_archive): the rows of the panel Builds,
their window, with current and the archive in tabs and one search for all, what one build or run holds, the end of
a log, the question before they are removed and the tag of a build. In the panel and in the window Space marks a
row; a copies the marked ones (none: the highlighted one) to the archive, Delete removes them, t tags the
highlighted build, f flashes it: the app does it."""

from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.widgets import Button, Checkbox, Input, OptionList, Static, TabbedContent, TabPane, Tabs
from textual.widgets.option_list import Option

from ... import actions
from ...project import fill, pipeline
from ..info import Drawing, InfoScreen, Row, Section
from ..panels import SECTION, Panel
from ..ui import ConfirmScreen
from ..view import View
from .common import Dialog

# the tabs of the panel Builds (B: the next one): every build of current, those of their own, those of runs
PANEL_TABS = ("all", "single", "pipelines")
PANEL_COLUMNS = {"all": ("Build", "Command", "Result", "Tag", "Size", "Run", "Archived"),
                 "single": ("Build", "Command", "Result", "Tag", "Size", "Archived"),
                 "pipelines": ("Build", "Command", "Result", "Tag", "Size", "Run", "Archived")}
MARK = "● "  # before the ID of a marked row (Space)


def panel_rows(rows, tab, marked=()):
    """The rows of a tab of the panel Builds: (the folder of the build, cells), under a heading for each role and
    variant. rows: of actions.act_archive.list_all, the newest first in each; Run: the run of a build of a run (All,
    Pipelines); Archived: yes when the archive has a copy; marked: the folders of the marked ones."""
    chosen = [r for r in rows if tab == "all" or (r["run"] is None) == (tab == "single")]
    groups = {}
    for row in chosen:
        groups.setdefault((row["role"], row["variant"]), []).append(row)
    found = []
    for (role, variant), entries in groups.items():
        heading = f"── {role}/{variant} ({len(entries)}) ──"
        found.append((f"{SECTION}{role}/{variant}", (heading, *[""] * (len(PANEL_COLUMNS[tab]) - 1))))
        for r in entries:
            archived = "yes" if r["in_archive"] else "-"
            result = "build.json unreadable" if r["time"] is None else r["result"] or "-"
            ident = MARK + r["id"] if str(r["path"]) in marked else r["id"]
            cells = [ident, r["command"] or "-", result, r["tag"] or "-", actions.act_output.mib(r["size"])]
            if tab != "single":
                cells.append(r["run"] or "-")
            cells.append(archived)
            found.append((str(r["path"]), tuple(cells)))
    return found


def panel_note(tab, board):
    """What a tab of the panel Builds says when it has no build (board: the one highlighted, None: every build; All
    shows every build)."""
    of = f" of {board} (kept by a run on it, kept for it, or flashed on it)" if board else ""
    if tab == "single":
        return f"no builds{of} in current outside the pipelines"
    if tab == "pipelines":
        return f"no builds{of} of runs of pipelines in current"
    return "no builds in current (a command keeps its build with archive_flash or archive_info)"


class BuildsPanel(Panel):
    """A tab of the panel Builds. Its keys work while its table has the focus; elsewhere a and Delete are of the
    boards, t of the tiles."""

    BINDINGS = [Binding("space", "app.mark_build", "Mark", show=False),
                Binding("a", "app.copy_builds", "Copy to the archive", show=False),
                Binding("delete", "app.remove_builds", "Remove", show=False),
                Binding("t", "app.tag_build", "Tag", show=False),
                Binding("f", "app.flash_build", "Flash", show=False)]


# t and f work on one build, as archive tag and archive flash do: said when some are marked
ONE_ONLY = {"tag": "t tags the highlighted build, not the marked ones",
            "flash": "f flashes the highlighted build, not the marked ones"}


class TagScreen(Dialog):
    """The tag of a build: dismissed with it (Enter, Save; "": the tag taken away), or None (Esc, Cancel). The tag
    is checked by actions.act_archive.plan_tag, as familiar archive tag checks it."""

    def __init__(self, ident, tag):
        super().__init__()
        self.ident, self.old = ident, tag

    def compose(self):
        with Vertical():
            yield Static(f"Tag of {self.ident}", classes="title", markup=False)
            yield Input(self.old, placeholder="e.g. v1.2")
            yield Static("empty: the tag is taken away", classes="hint", markup=False)
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self.dismiss(self.query_one(Input).value.strip())

    def on_button_pressed(self, event):
        self.dismiss(self.query_one(Input).value.strip() if event.button.id == "save" else None)


class RemoveScreen(ConfirmScreen):
    """The question before builds or runs are removed: dismissed with "remove" (Remove, y), "copy" (Copy to the
    archive first: only when copy is true) or None (Cancel, n, Esc; Cancel has the focus)."""

    def __init__(self, question, details, source, copy):
        super().__init__(question, details, source)
        self.copy = copy

    def buttons(self):
        found = [Button("Cancel", id="no")]
        if self.copy:
            found.append(Button("Copy to the archive first", id="copy", variant="primary"))
        return found + [Button("Remove", id="yes", variant="error")]

    def on_button_pressed(self, event):
        self.dismiss({"yes": "remove", "copy": "copy"}.get(event.button.id))

    def action_answer(self, answer):
        self.dismiss("remove" if answer else None)


# the tabs of the window: the builds and the runs, of current and of the archive
KINDS = (("current-builds", "Current builds"), ("current-runs", "Current runs"),
         ("archive-builds", "Archive builds"), ("archive-runs", "Archive runs"))
SEARCHED = ("id", "role", "variant", "command", "result", "tag", "run", "pipeline")


def matches(row, text, boards):
    """Whether a row has text in what is shown of it, or in the name of a board of its role (boards: {role: [the
    boards that have it]})."""
    found = [row.get(key) for key in SEARCHED] + boards.get(row.get("role"), [])
    return text in "\n".join(str(f) for f in found if f).casefold()


def lines(kind, rows):
    """The rows of a tab as the command line shows them: [(text, the index of its row, or None for a heading or a
    line that says there is none)]."""
    archived = kind.startswith("archive")
    if kind.endswith("runs"):
        texts = actions.act_archive.list_runs_lines(rows, archived)
    else:
        texts = actions.act_archive.list_lines(rows, archived)
    if not rows:
        return [(text, None) for text in texts]
    found, index = [], 0
    for text in texts:
        if text.startswith("  "):  # a row; a heading has no indent
            found.append((text[2:], index))
            index += 1
        else:
            found.append((text, None))
    return found


def _time(text):
    try:
        return actions.act_history.time_text(text) if isinstance(text, str) else None
    except ValueError:
        return None


def _seconds(value):
    return actions.act_pipeline_history.seconds_text(round(value)) if isinstance(value, (int, float)) else None


def _size(value):
    return actions.act_output.mib(value) if isinstance(value, int) else None


def _result(found):
    code = found.get("exit_code")
    return f"{found.get('result')} (exit code {code})" if code is not None else found.get("result")


def build_sections(row, found):
    """One build: row of actions.act_archive.list_all, found: its build.json (None: it cannot be read)."""
    where = (Row("run", row.get("run")), Row("folder", row["path"]))
    if found is None:
        return [Section("BUILD", (*where, "build.json cannot be read"))]

    def copy(folder, entry):
        name, source, digest = f"{folder}/{entry.get('name')}", entry.get("path"), entry.get("sha256")
        if entry.get("missing"):
            return Row(name, "missing: it was not there when the build ended", source, "warning")
        hint = [f"SHA-256 {digest}"] if digest else []
        hint += [f"from {source}"] if source else []
        return Row(name, _size(entry.get("size")), "\n".join(hint) or None)

    files = tuple(copy(folder, entry) for folder, key in (("files", "flash"), ("config", "info"))
                  for entry in found.get(key) or () if isinstance(entry, dict))
    steps = found.get("steps")
    return [
        Section("BUILD", (Row("ID", found.get("id")), Row("tag", found.get("tag")),
                          Row("command", found.get("command")), Row("variant", found.get("variant")),
                          Row("role", found.get("role")), Row("result", _result(found)),
                          Row("started", _time(found.get("time"))), Row("took", _seconds(found.get("duration_s"))),
                          Row("size", _size(found.get("size"))),
                          Row("familiar", found.get("familiar")), *where)),
        Section("STEPS", tuple(Row(str(i), fill.show(step)) for i, step in enumerate(steps, 1))
                if isinstance(steps, list) and steps else ("not written down (a step on a board)",)),
        Section("FILES", files or ("none",)),
    ]


def run_steps(found):
    """The steps of a run.json (None: it cannot be read)."""
    return [s for s in (found or {}).get("steps") or () if isinstance(s, dict)]


def run_sections(row, found, logs):
    """One run of a pipeline: row of actions.act_archive.list_runs, found: its run.json (None: it cannot be read),
    logs: the log of each of its steps (run_steps), or None."""
    where = (Row("folder", row["path"]),)
    if found is None:
        return [Section("RUN", (*where, "run.json cannot be read"))]

    def step(s, log):
        what = pipeline.label(s.get("kind"), s.get("name"), s.get("variant"))
        board = f" on {s['board']}" if s.get("board") else ""
        done = ", ".join(text for text in (s.get("result"), _seconds(s.get("seconds"))) if text)
        hint = []
        if s.get("build"):
            hint.append(f"build {s['build']}" + ("" if log else " (removed)"))
        if s.get("log"):
            hint.append(f"log logs/{s['log']}")
        return Row(str(s.get("place")), f"{what}{board}: {done}", "\n".join(hint) or None, "name")

    steps = run_steps(found)
    return [
        Section("RUN", (Row("ID", found.get("id")), Row("pipeline", found.get("pipeline")),
                        Row("tag", found.get("tag")), Row("result", found.get("result")),
                        Row("started", _time(found.get("time"))), Row("took", _seconds(found.get("duration_s"))),
                        Row("profile", found.get("profile")),
                        Row("familiar", found.get("familiar")), *where)),
        Section("STEPS", tuple(step(s, log) for s, log in zip(steps, logs)) or ("none",)),
    ]


def space_text(data):
    """The line of the space under the Bar: what current and the archive take, how many builds and runs each has
    (those of the tabs, before the search), and the free space of the disk; data: of BuildsView, space of
    actions.act_archive.space."""
    space, mib = data["space"], actions.act_output.mib

    def part(name, size, kind):
        return f"{name}: {mib(size)}, {len(data[f'{kind}-builds'])} build(s), {len(data[f'{kind}-runs'])} run(s)"

    found = [part("current", space["current"], "current"), part("archive", space["archive"], "archive")]
    if space["free"] is not None:
        found.append(f"free: {actions.act_output.gib(space['free'])}")
    return " · ".join(found)


class BuildsView(View):
    """The builds and the runs of current and of the archive, a tab each, as archive list shows them. / goes to the
    search: it leaves the rows with that text (an ID, a role, the name of a board of the role, a variant, a tag, a
    pipeline) in every tab; only failed: the ones that did not end ok. Up and Down choose a row, Left and Right the
    tab; Enter or a click calls opened(kind, row). Space marks a row of a tab; a and Delete call act("copy" or
    "remove", kind, rows): the marked rows of the tab shown, none: the highlighted one; t and f call act("tag" or
    "flash", kind, [the highlighted row]). data: {kind: rows, "space": of actions.act_archive.space}, the space in a
    line under the Bar; boards: {role: [the boards that have it]}. In its window (BuildsScreen) or in a tab of its
    own."""

    BINDINGS = [("slash", "search", "Search"), Binding("space", "mark", "Mark"), ("a", "copy", "Copy to the archive"),
                ("delete", "remove", "Remove"), ("t", "tag", "Tag"), ("f", "flash", "Flash"),
                ("up", "scroll(-1)", "Up"), ("down", "scroll(1)", "Down"), ("pageup", "scroll(-10)", "Page up"),
                ("pagedown", "scroll(10)", "Page down"), ("left", "sideways(-1)", "Tab before"),
                ("right", "sideways(1)", "Next tab")]
    DEFAULT_CSS = """
    BuildsView OptionList { border: none; padding: 0; background: $surface; }
    BuildsView .space { color: $text-muted; }
    BuildsView TabbedContent, BuildsView ContentSwitcher, BuildsView TabPane { height: auto; }
    BuildsView.in-tab TabbedContent, BuildsView.in-tab ContentSwitcher, BuildsView.in-tab TabPane { height: 1fr; }
    BuildsView.in-tab OptionList { height: 1fr; }
    """

    def __init__(self, title, data, boards, opened, act):
        super().__init__("builds", title)
        self.data, self.boards, self.opened, self.act = data, boards, opened, act
        self.shown = {kind: list(data[kind]) for kind, _ in KINDS}
        self.marked = {kind: set() for kind, _ in KINDS}  # the folders of the marked rows of each tab

    def compose(self):
        yield Static(self.title_text, classes="title", markup=False)
        yield self.bar(Input(placeholder="/ search: ID, role, board, tag, …", id="search", compact=True),
                       Checkbox("only failed", id="failed", compact=True))
        yield Static(space_text(self.data), id="space", classes="space", markup=False)
        with TabbedContent():
            for kind, label in KINDS:
                with TabPane(label, id=kind):
                    yield OptionList(id=f"{kind}-list")

    def on_mount(self):
        for tabs in self.query(Tabs):
            tabs.can_focus = False  # Left and Right work from the lists
        self.show()

    def focus_first(self):
        self._list().focus()

    def show(self, keep=False):
        """The rows that the search and only failed leave; the titles of the tabs say how many. keep: the highlighted
        row stays where it is (a mark, the data read again)."""
        text = self.query_one("#search", Input).value.strip().casefold()
        failed = self.query_one("#failed", Checkbox).value
        for kind, label in KINDS:
            rows = [r for r in self.data[kind] if matches(r, text, self.boards) and (not failed or r["result"] != "ok")]
            self.shown[kind] = rows
            found = lines(kind, rows) if rows or not self.data[kind] else [("nothing found", None)]
            shown = self.query_one(f"#{kind}-list", OptionList)
            before = shown.highlighted
            shown.clear_options()
            shown.add_options([Option(Content(self._line(kind, rows, line, i)), id=None if i is None else str(i),
                                      disabled=i is None) for line, i in found])  # Content: a tag may hold [ ]
            if keep and before is not None and before < len(found) and found[before][1] is not None:
                shown.highlighted = before
            else:
                shown.highlighted = next((n for n, (_, i) in enumerate(found) if i is not None), None)
            self.query_one(TabbedContent).get_tab(kind).label = f"{label} ({len(rows)})"

    def _line(self, kind, rows, line, index):
        if index is None:  # a heading
            return line
        return (MARK if str(rows[index]["path"]) in self.marked[kind] else "  ") + line

    def reload(self, data):
        """The data read again, after a copy, a removal or a tag: the marks go."""
        self.data = data
        self.marked = {kind: set() for kind, _ in KINDS}
        self.query_one("#space", Static).update(space_text(data))
        self.show(keep=True)

    def _highlighted(self):
        """(the tab shown, its highlighted row or None)."""
        kind, shown = self.query_one(TabbedContent).active, self._list()
        if shown.highlighted is None:
            return kind, None
        option = shown.get_option_at_index(shown.highlighted)
        return kind, None if option.id is None else self.shown[kind][int(option.id)]

    def action_mark(self):
        kind, row = self._highlighted()
        if row is not None:
            self.marked[kind] ^= {str(row["path"])}
            self.show(keep=True)

    def _chosen(self, what):
        kind, row = self._highlighted()
        marked = [r for r in self.data[kind] if str(r["path"]) in self.marked[kind]]
        if marked or row is not None:
            self.act(what, kind, marked or [row])

    def action_copy(self):
        self._chosen("copy")

    def action_remove(self):
        self._chosen("remove")

    def _one(self, what):
        kind, row = self._highlighted()
        if self.marked[kind]:
            self.app.notify(ONE_ONLY[what])
        self.act(what, kind, [row] if row is not None else [])

    def action_tag(self):
        self._one("tag")

    def action_flash(self):
        self._one("flash")

    def on_input_changed(self, event):
        self.show()

    def on_checkbox_changed(self, event):  # the one of View is called too: always open in a new tab
        if event.checkbox.id == "failed":
            self.show()

    def on_input_submitted(self, event):
        self._list().focus()

    def action_search(self):
        self.query_one("#search", Input).focus()

    def on_tabbed_content_tab_activated(self, event):
        if not isinstance(self.screen.focused, Input):
            self._list().focus()

    def _list(self):
        return self.query_one(f"#{self.query_one(TabbedContent).active}-list", OptionList)

    def action_scroll(self, lines):  # from the search or the buttons: the list of the tab shown
        shown = self._list()
        if shown.highlighted is not None:
            shown.highlighted = min(max(shown.highlighted + lines, 0), shown.option_count - 1)

    def action_sideways(self, step):
        for tabs in self.query(Tabs):
            tabs.action_next_tab() if step > 0 else tabs.action_previous_tab()

    def on_option_list_option_selected(self, event):
        if self.screen.is_active:  # a double click comes twice: one window
            kind = event.option_list.id.removesuffix("-list")
            self.opened(kind, self.shown[kind][int(event.option.id)])


class BuildsScreen(InfoScreen):
    """The window of BuildsView (its keys and its parts are there, its Bar too); view: the BuildsView."""

    DEFAULT_CSS = """
    BuildsScreen > Vertical { width: 130; }
    """
    FRAME = InfoScreen.FRAME + 1  # the line of the space
    FIRST = "#current-builds-list"

    def __init__(self, view):
        super().__init__(view.title_text, (), view=view.view_name)  # the Bar: in the view
        self.tabs = True
        self.view_widget = view

    def compose(self):
        with Vertical():
            yield self.view_widget

    def reload(self, data):
        self.view_widget.reload(data)

    def fit(self, height):
        super().fit(height)
        most = max(len(lines(kind, self.view_widget.data[kind])) for kind, _ in KINDS)
        for shown in self.query(OptionList):  # the same height for every tab, also while the search leaves fewer
            shown.styles.height = max(3, min(most, shown.styles.max_height.value))


class DetailsScreen(InfoScreen):
    """What one build or run holds, with a button for its logs: pressed, it calls logs()."""

    FIRST = "#logs"

    def __init__(self, title, body, label, logs):
        super().__init__(title, body)
        self.label, self.logs = label, logs

    def button_rows(self):
        return [[("logs", self.label), ("close", "Close")]]

    async def pressed(self, button_id):
        if button_id == "logs":
            self.logs()
        else:
            self.dismiss(None)


class LogScreen(InfoScreen):
    """The end of a log (actions.act_archive.log_tail), its last line in sight, and where the whole file is."""

    def __init__(self, path, found, more):
        end = (f"the last {len(found)} lines; the whole log is in the file" if more else f"{len(found)} lines", "hint")
        super().__init__(f"log {path.name}", (Row("file", path), Drawing("\n".join(found) or "(empty)")), end)

    def on_mount(self):  # the one of InfoScreen is called too: the focus
        self.call_after_refresh(lambda: self.query_one("VerticalScroll").scroll_end(animate=False))
