# SPDX-License-Identifier: Apache-2.0
"""The TUI application: the menu bar and its menus, the panels (boards, commands, variants), the tabs with the
output of the runs, the dialogs that show information, and the actions it runs.

Everything works with the mouse and with the keyboard: a click, or Tab and Enter; Esc closes a menu or a dialog.
Every action runs in its own worker thread, several at once (not the same one twice): its questions come as dialogs
(TuiUi, one dialog at a time), its errors as notifications. A port is used by one action of this TUI at a time; a
monitor gives its port to another action after a yes.
A run works on what is highlighted: the command, its variant, and the board (for a command with board = true).
The outputs are tabs, or tiles in two columns (v); s and x work on the tab or tile chosen; z gives it the window.
"""

import dataclasses
import re
import shlex
import threading
import time
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Footer, Input, OptionList, SelectionList, Static, TabbedContent
from textual.widgets.option_list import Option

from .. import __version__, actions, boards, config, context, log, profiles, project, runner
from ..errors import FamiliarError
from .board import (NEW_ROLE, AddBoardScreen, BoardScreen, ExtraRolesScreen, NoteScreen, RenameScreen, RoleDefScreen,
                    RoleScreen, board_sections, history_screen, presents_itself)
from .info import InfoScreen, Row, Section, tilde
from .output import Output, OutputPane, TabOutput, Tile
from .panels import (Panel, board_rows, command_rows, command_sections, script_details, script_path,
                     script_rows, variant_rows)
from .pipeline import pipeline_rows, pipeline_sections, step_rows
from .project import NewProjectScreen, ProjectScreen, device_sections, project_sections
from .ui import ChooseScreen, ConfirmScreen, TuiUi

# (key, title, items): an item is (action, label); the action is a method action_<name> of the app.
MENUS = (
    ("familiar", "Familiar", (("about", "About familiar"), ("doctor", "Check the setup (doctor)"), ("quit", "Quit"))),
    ("profile", "Profile", (("profile", "Show the profile"), ("switch_profile", "Switch profile  p"),
                            ("profile_create", "Create a profile"),
                            ("config_check", "Check the configuration"), ("trust", "Trust the configuration"),
                            ("profile_path", "Set a folder (paths)"))),
    ("project", "Project", (("project", "Show the project"), ("project_create", "Create a configuration"))),
    ("roles", "Roles", (("roles", "Show the roles"), ("role_add", "Add a role"), ("role_help", "What a role means"),
                        ("role_remove", "Remove a role"))),
    ("commands", "Commands", (("outputs", "Outputs (list, remove)"), ("next_panel", "Scripts, pipelines  c"))),
    ("view", "View", (("refresh", "Refresh  F5"), ("view_toggle", "Tabs or tiles  v"),
                      ("zoom", "Zoom the output  z"), ("history", "History"))),
    ("help", "Help", (("keys", "Keys"),)),
)

def _keys(title, *rows):
    return Section(title, tuple(Row(key, what, kind="name") for key, what in rows))


KEYS = (  # a tab for each
    _keys("General",
          ("q", "quit"),
          ("F1", "this window"),
          ("F5", "refresh the boards, the commands and the variants (the boards also by themselves: "
                 "[tui] boards_refresh, 2s if not set)"),
          ("p", "switch the profile, in this TUI only (not while an action runs)"),
          ("Up, Down", "the row before, the next row in a panel"),
          ("Tab", "the next item (Shift+Tab: the one before)"),
          ("Enter", "open a menu, choose an item; on a board, a command, a script or a pipeline: its details (a double "
                    "click too)"),
          ("Esc", "close a menu or a dialog"),
          ("Mouse", "click the menu bar, the items and the keys at the bottom")),
    _keys("Run",
          ("c", "the panel of the commands, then of the scripts, then of the pipelines (a click on its title too); r, "
                "R, d and Enter work on what it shows; under the scripts: what the highlighted one says of itself at "
                "its start; under the pipelines: the steps"),
          ("r", "run the highlighted command: its highlighted variant, on the highlighted board; or the script; or the "
                "pipeline, on the boards with the roles of its steps (asks once, before the first step)"),
          ("R", "run it with options (Shift+r): the arguments after -- (args = true), save the output, stop after a "
                "time; then Run or Dry run (not a pipeline: its options are in its file)"),
          ("d", "dry run: what would run, in a new tab; nothing runs"),
          ("s", "stop the action of the tab or tile chosen")),
    _keys("Boards",
          ("m", "the monitor of the highlighted board, in a new tab (it never restarts the board)"),
          ("M", "the monitor with a restart of the board first (asks; Shift+m)"),
          ("o", "the monitor with options: save the output, stop after a time, a restart first"),
          ("a", "add the highlighted unknown board to your collection, with a role"),
          ("Enter", "its details: its roles, its note, its name"),
          ("i", "in the details: show the identifier"),
          ("h", "the history of the highlighted board (also in its details): in this project, and full; of all the "
                "boards, and of the pipelines: the menu View"),
          ("Delete", "remove the highlighted board from your collection (asks first)")),
    _keys("View",
          ("v", "the outputs as tabs, or as tiles in two columns (a click chooses a tile)"),
          ("z", "zoom: the tab or tile chosen in the whole window, again z: back; the other actions go on, the keys "
                "of the panels (r, d, m, a, ...) do nothing meanwhile"),
          ("x", "close the tab or tile chosen (not while it runs)")),
    _keys("Windows",
          ("Up, Down", "scroll what does not fit (PageUp, PageDown: ten lines)"),
          ("Left, Right", "the tab before, the next tab; a wide drawing: scroll it"),
          ("Enter", "close it; on a device of the project: its parts and its wiring"),
          ("Esc", "close it")),
)

# the actions on the highlighted rows of the panels: not while the panels are hidden (zoom)
PANEL_ACTIONS = ("run", "run_options", "dry_run", "monitor", "monitor_reset", "monitor_options", "add_board",
                 "remove_board", "next_panel", "board_history")
SIDES = ("commands", "scripts", "pipelines")  # what the right side shows, one of them (c: the next one)

TAKE_WAIT_S = 5  # how long an action waits for the monitor it stops to give the port back
WAIT_S = 0.05


class MenuScreen(ModalScreen):
    """One open menu, under its title in the menu bar: dismissed with the chosen action, or None."""

    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = """
    MenuScreen { align: left top; }
    MenuScreen OptionList { width: 30; height: auto; max-height: 12; border: round $accent; }
    """

    def __init__(self, items, x):
        super().__init__()
        self.items, self.x = items, x

    def compose(self) -> ComposeResult:
        yield OptionList(*(Option(label, id=action) for action, label in self.items))

    def on_mount(self):
        menu = self.query_one(OptionList)
        menu.styles.offset = (self.x, 1)
        menu.highlighted = 0
        menu.focus()

    def on_option_list_option_selected(self, event):
        self.dismiss(event.option.id)

    def on_click(self, event):
        """A click outside the menu closes it, as Esc does."""
        if not self.query_one(OptionList).region.contains(event.screen_x, event.screen_y):
            self.dismiss(None)


class PathScreen(ModalScreen):
    """A folder of [paths] in the profile: its name (e.g. scripts) and the folder; dismissed with (name, folder)
    (Enter in the folder, Save; an empty folder takes the path away), or None (Esc, Cancel)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    PathScreen { align: center middle; }
    PathScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                            background: $surface; }
    PathScreen .title { text-style: bold; margin-bottom: 1; }
    PathScreen Horizontal { height: auto; margin-top: 1; }
    PathScreen Button { margin-right: 2; }
    """

    def __init__(self, profile, folders):
        super().__init__()
        self.profile, self.folders = profile, dict(folders)

    def compose(self):
        with Vertical():
            yield Static(f"a folder of profile {self.profile}: over the one of the project, e.g. {{scripts}} in "
                         "its commands; an empty folder takes the path away", classes="title", markup=False)
            yield Input("scripts", placeholder="the name, e.g. scripts, or scripts_sd for one more folder", id="name")
            yield Input(self.folders.get("scripts", ""), placeholder="the folder, e.g. ~/dev/scripts", id="folder")
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one("#name", Input).focus()

    def on_input_changed(self, event):
        """The folder of the name typed, if the profile has it already."""
        if event.input.id == "name" and event.value in self.folders:
            self.query_one("#folder", Input).value = self.folders[event.value]

    def on_input_submitted(self, event):
        if event.input.id == "name":
            self.query_one("#folder", Input).focus()
        else:
            self._done()

    def on_button_pressed(self, event):
        if event.button.id == "save":
            self._done()
        else:
            self.dismiss(None)

    def _done(self):
        self.dismiss((self.query_one("#name", Input).value.strip(), self.query_one("#folder", Input).value.strip()))


class ProfileScreen(ModalScreen):
    """A new profile: its name, the project folder and the configuration file (both may be empty); dismissed with
    (name, folder, file) (Enter in the last field, Create), or None (Esc, Cancel). values: what the fields hold."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    ProfileScreen { align: center middle; }
    ProfileScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                               background: $surface; }
    ProfileScreen .title { text-style: bold; margin-bottom: 1; }
    ProfileScreen .hint { color: $text-muted; }
    ProfileScreen Horizontal { height: auto; margin-top: 1; }
    ProfileScreen Button { margin-right: 2; }
    """

    FIELDS = (
        ("name", "e.g. lab", "the name: letters, digits, - and _"),
        ("project", "e.g. ~/src/my-project", "the project folder (may be empty): in it and below, this profile is "
                                              "chosen by itself"),
        ("config", "e.g. ~/src/my-project/familiar.toml", "the configuration file (may be empty: then the nearest "
         "familiar.toml, in the folder familiar starts in or above it)"),
    )

    def __init__(self, values=("", "", "")):
        super().__init__()
        self.values = values

    def compose(self):
        with Vertical():
            yield Static("create a profile", classes="title")
            for (key, example, hint), value in zip(self.FIELDS, self.values):
                yield Static(hint, classes="hint", markup=False)
                yield Input(value, placeholder=example, id=key)
            with Horizontal():
                yield Button("Create", id="create")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one("#name", Input).focus()

    def on_input_submitted(self, event):
        if event.input.id == "config":
            self._done()
        else:
            self.focus_next()

    def on_button_pressed(self, event):
        if event.button.id == "create":
            self._done()
        else:
            self.dismiss(None)

    def _done(self):
        self.dismiss(tuple(self.query_one(f"#{key}", Input).value.strip() for key, _, _ in self.FIELDS))


class OutputsScreen(ModalScreen):
    """The outputs of the commands (builds), a line each, to tick: dismissed with the list of the indexes of the ones
    to remove (Remove), or None (Esc, Close). Nothing is ticked at first; the app asks before it removes."""

    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = """
    OutputsScreen { align: center middle; }
    OutputsScreen > Vertical { width: 110; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                               background: $surface; }
    OutputsScreen .title { text-style: bold; margin-bottom: 1; }
    OutputsScreen SelectionList { height: auto; max-height: 12; }
    OutputsScreen Horizontal { height: auto; margin-top: 1; }
    OutputsScreen Button { margin-right: 2; }
    """

    def __init__(self, lines):
        super().__init__()
        self.lines = list(lines)

    def compose(self):
        with Vertical():
            yield Static("the outputs of the commands; tick the ones to remove (it asks first)", classes="title",
                         markup=False)
            yield SelectionList(*((Content(line), i) for i, line in enumerate(self.lines)))  # Content: no markup
            with Horizontal():
                yield Button("Remove", id="remove", disabled=True)
                yield Button("Select all", id="all")
                yield Button("Close", id="close")

    def on_mount(self):
        self.query_one(SelectionList).focus()

    def on_selection_list_selected_changed(self, event):
        self.query_one("#remove", Button).disabled = not event.selection_list.selected

    def on_button_pressed(self, event):
        if event.button.id == "all":
            self.query_one(SelectionList).select_all()
        else:
            self.dismiss(sorted(self.query_one(SelectionList).selected) if event.button.id == "remove" else None)


class OptionsScreen(ModalScreen):
    """The options of a run (R) or of a monitor (o), as the command line has them: the arguments after -- (a run;
    the field only for a command with args = true), --save [FILE], --duration TIME, a restart first (a monitor, as
    M). last: the fields of the last time (args, save, file, duration, reset). Dismissed with a dict: how (the
    button: run, dry or monitor), extra (None: no --; [] when the field is empty: no arguments, not default_args),
    save (None, "" for a new file, or the file), duration and duration_text, reset, fields (to keep for the next
    time); or with None (Esc, Cancel). A wrong value is told here and the dialog stays."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    OptionsScreen { align: center middle; }
    OptionsScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                               background: $surface; }
    OptionsScreen .title { text-style: bold; margin-bottom: 1; }
    OptionsScreen .label { margin-top: 1; }
    OptionsScreen #error { color: $error; height: auto; }
    OptionsScreen Horizontal { height: auto; margin-top: 1; }
    OptionsScreen Button { margin-right: 2; }
    """

    def __init__(self, title, folder, last=None, args=None, monitor=False, script=False):
        """folder: where a save without a file goes, as shown; args: None for a monitor; True or False: the command
        takes arguments after -- or not; script: a script, not a command (it has no default_args)."""
        super().__init__()
        self.title_text, self.folder, self.last = title, folder, dict(last or {})
        self.args, self.monitor, self.script = args, monitor, script

    def compose(self):
        last = self.last
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            if not self.monitor:
                takes = bool(self.args)
                if self.script:
                    label, example = "arguments after -- (empty: none)", 'e.g. /media/card --name "two words"'
                else:
                    label = ("arguments after -- (empty: none, not its default_args)" if takes else
                             "arguments after --: this command takes none (args = true in familiar.toml)")
                    example = "e.g. -s sample.basic.helloworld"
                yield Static(label, classes="label", markup=False)
                yield Input(last.get("args", "") if takes else "", placeholder=example, id="args",
                            disabled=not takes)
            yield Checkbox("save the output, each line with the time of the computer", last.get("save", False),
                           id="save", classes="label")
            yield Input(last.get("file", ""), placeholder=f"the file; empty: a new file in {self.folder}/",
                        id="file", disabled=not last.get("save", False))
            yield Static("stop after this time (empty: no limit)", classes="label", markup=False)
            yield Input(last.get("duration", ""), placeholder="e.g. 30s, 15m, 2h, 2d", id="duration")
            if self.monitor:
                yield Checkbox("restart the board first (it asks; as M)", last.get("reset", False), id="reset",
                               classes="label")
            yield Static("", id="error", markup=False)
            with Horizontal():
                if self.monitor:
                    yield Button("Monitor", id="monitor")
                else:
                    yield Button("Run", id="run")
                    yield Button("Dry run", id="dry")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        next(field for field in self.query(Input) if not field.disabled).focus()

    def on_checkbox_changed(self, event):
        if event.checkbox.id == "save":
            self.query_one("#file", Input).disabled = not event.value

    def on_input_submitted(self, event):
        self._done("monitor" if self.monitor else "run")

    def on_button_pressed(self, event):
        if event.button.id == "cancel":
            self.dismiss(None)
        else:
            self._done(event.button.id)

    def _error(self, text):
        self.query_one("#error", Static).update(text)

    def _done(self, how):
        fields = {"save": self.query_one("#save", Checkbox).value, "file": self.query_one("#file", Input).value.strip(),
                  "duration": self.query_one("#duration", Input).value.strip()}
        extra = None
        if self.args:
            fields["args"] = self.query_one("#args", Input).value
            try:
                extra = shlex.split(fields["args"])
            except ValueError as e:  # e.g. "No closing quotation"
                self._error(f"{e}: close the quote, or put a \\ before it")
                return
        duration = None
        if fields["duration"]:
            try:
                duration = runner.parse_duration(fields["duration"])
            except FamiliarError as e:
                self._error(str(e))
                return
        if self.monitor:
            fields["reset"] = self.query_one("#reset", Checkbox).value
        self.dismiss({"how": how, "extra": extra, "save": fields["file"] if fields["save"] else None,
                      "duration": duration, "duration_text": fields["duration"] or None,
                      "reset": fields.get("reset", False), "fields": fields})


class FamiliarApp(App):
    """The TUI of one run: ctx is its Context, as for a command of the command line."""

    TITLE = "familiar"
    CSS = """
    #menubar { dock: top; height: 1; background: $panel; }
    #menubar Button { height: 1; min-width: 0; border: none; padding: 0 1; background: $panel; }
    #menubar Button:hover, #menubar Button:focus { background: $accent; }
    #menubar .spacer { width: 1fr; }
    /* a button has the background of its dialog: the frame tells them apart, in the colours of the panels */
    ModalScreen Button { border: round $primary; }
    ModalScreen Button:hover, ModalScreen Button:focus { border: round $accent; }
    #where { width: auto; padding: 0 1; color: $text-muted; }
    #panels { height: 1fr; }
    #boards, #right { width: 1fr; }
    #right.scripts #commands, #right.scripts #variants, #scripts { display: none; }
    #right.scripts #scripts { display: block; }
    #about { display: none; height: auto; max-height: 50%; border: round $primary; padding: 0 1; }
    #about:focus { border: round $accent; }
    #right.scripts #about.described { display: block; }
    #right.pipelines #commands, #right.pipelines #variants, #pipelines, #steps { display: none; }
    #right.pipelines #pipelines, #right.pipelines #steps { display: block; }
    #outputs { height: 1fr; display: none; }
    #tabs { height: 1fr; }
    #tiles { layout: grid; grid-size: 2; grid-rows: 1fr; grid-gutter: 0 1; height: 1fr; }
    #outputs.zoomed Tile { display: none; }
    #outputs.zoomed Tile.chosen { display: block; column-span: 2; }
    """
    BINDINGS = [("q", "quit", "Quit"), ("f1", "keys", "Keys"), ("f5", "refresh", "Refresh"), ("r", "run", "Run"),
                Binding("R", "run_options", "Run with options", show=False),
                Binding("o", "monitor_options", "Monitor with options", show=False),
                Binding("h", "board_history", "History of the board", show=False),
                ("d", "dry_run", "Dry run"), ("m", "monitor", "Monitor"), ("M", "monitor_reset", "Monitor+reset"),
                ("a", "add_board", "Add board"), Binding("delete", "remove_board", "Remove board", show=False),
                ("s", "stop", "Stop"), ("x", "close_tab", "Close"), ("v", "view_toggle", "Tabs/tiles"),
                ("z", "zoom", "Zoom"), ("c", "next_panel", "Scripts/pipelines"),
                ("p", "switch_profile", "Profile")]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.ui = TuiUi(self, "familiar")  # what the app reads itself; every action has its own TuiUi
        self.started_log = ctx.log  # p switches self.ctx; this log stays the command line's to close
        self.boards_error = None  # the last error of the Boards panel: it goes to the log once, not every time
        self.running = []  # the TuiUi of every action that runs now
        self.dialog_lock = threading.Lock()  # one dialog of an action at a time
        self.port_lock = threading.Lock()
        self.taken = {}  # port -> the TuiUi of the action that uses it: ports.holders never names this process
        self.outputs = []  # every Output, in the order they came
        self.outputs_made = 0
        self.selected = None  # the Output of the tab or tile chosen
        self.view = "tabs"  # or "tiles"
        self.zoomed = False  # the output chosen has the whole window (z)
        self.before_zoom = None  # the widget that had the focus before
        self.side = SIDES[0]  # what the right side shows (c)
        self.pipelines = {}  # name -> the row of each pipeline in the panel (actions.pipeline.list_all)
        self.scripts = {}  # file -> the row of each script in the panel (actions.script.rows_of)
        self.last_options = {}  # ("run", command), ("monitor", board) or ("script", file) -> the fields of
                                # its options the last time, in this TUI only, never saved

    @property
    def busy(self):
        """The names of the actions that run now, or None."""
        return ", ".join(ui.name for ui in self.running) or None

    def compose(self) -> ComposeResult:
        with Horizontal(id="menubar"):
            for key, title, _ in MENUS:
                yield Button(title, id=f"menu-{key}")
            yield Static(classes="spacer")
            yield Static(f"profile {self.ctx.profile}", id="where", markup=False)
        with Horizontal(id="panels"):
            yield Panel("Boards", ("Board", "Type", "Role", "State", "Port", "Note", "Last run"),
                        id="boards")
            with Vertical(id="right"):
                yield Panel("Commands", ("Command", "Help"), id="commands")
                yield Panel("Variants", ("Variant", "State", "Help"), id="variants")
                yield Panel("Scripts", ("Script", "Help"), id="scripts")
                with VerticalScroll(id="about"):
                    yield Static(markup=False)
                yield Panel("Pipelines", ("Pipeline", "Last run", "Help"), id="pipelines")
                yield Panel("Steps", ("", "Step"), id="steps")
        with Vertical(id="outputs"):
            yield TabbedContent(id="tabs")
        yield Footer()

    def on_mount(self):
        self._title_panels()
        self.refresh_panels()
        self.query_one("#commands", Panel).query_one("DataTable").focus()  # not the menu bar: the arrows work at once
        self.set_interval(self.ctx.boards_refresh, self.refresh_boards)  # connected, busy, not connected

    def notify(self, message, *, markup=False, **options):
        """The text as it is: a path or a name in it may hold [ ]."""
        super().notify(message, markup=markup, **options)

    def _failed(self, name, error):
        """As in the command line: the kind of the error in the log, its text (paths) only with --debug."""
        self.ctx.log.error("tui: %s failed (%s)", name, type(error).__name__)
        self.ctx.log.debug("error: %s", error)

    def refresh_boards(self):
        """Read the boards again: which are connected, which busy. Called by a timer and by the end of an action, so
        also while the app closes: its widgets go one by one then (a table before its panel), nothing to refresh."""
        if not self.is_running:
            return
        panel = self.query_one("#boards", Panel)
        try:
            rows = actions.board.list_all(self.ctx, all_=True)
        except FamiliarError as e:
            if str(e) != self.boards_error:
                self._failed("boards", e)
            self.boards_error = str(e)
            panel.show([], str(e))
            return
        self.boards_error = None
        with self.port_lock:
            taken = dict(self.taken)
        for row in rows:
            ui = taken.get(row["port"])
            if ui is not None:
                row["in_use"] = row["in_use"] + [f"{ui.here} here"]
        panel.show(board_rows(rows), "" if any(r["port"] for r in rows) else "no USB serial port connected")

    def refresh_panels(self):
        """Read the boards and the commands again; the highlighted rows stay where they were."""
        if not self.is_running:  # the app closes
            return
        self.refresh_boards()
        panel = self.query_one("#commands", Panel)
        try:
            rows = actions.run.commands(self.ctx)
        except FamiliarError as e:
            self._failed("commands", e)
            panel.show([], str(e))
        else:
            panel.show(command_rows(rows), "" if rows else "no commands")
        self.show_variants(panel.current())
        self.show_scripts()
        self.show_pipelines()

    def _title_panels(self):
        """Commands | Scripts | Pipelines as the title of each, the one shown marked; a click on a word shows it."""
        for name in SIDES:
            words = [f"[{'bold reverse ' if which == name else ''}@click=app.show_panel('{which}')]{which.title()}[/]"
                     for which in SIDES]
            self.query_one(f"#{name}", Panel).border_title = " | ".join(words)

    def show_scripts(self):
        """The scripts of every folder, under its name, and the ones used last."""
        panel = self.query_one("#scripts", Panel)
        try:
            folders = [(f.title, actions.script.rows_of(f) if f.where.is_dir() else None)
                       for f in actions.script.folders(self.ctx)]
        except FamiliarError as e:  # no folder is set: not a failure
            self.scripts = {}
            self.show_about()
            panel.show([], f"{e}; here: the menu Profile, Set a folder (paths), the name scripts")
            return
        except OSError as e:
            self.scripts = {}
            self.show_about()
            panel.show([], f"the scripts cannot be read ({e.strerror})")
            return
        self.scripts = {row["path"]: row for _, rows in folders for row in rows or ()}
        panel.show(script_rows(folders, actions.script.recent(self.ctx)), "" if self.scripts else "no scripts")
        self.show_about()

    def show_about(self):
        """Under the scripts: the whole description the highlighted one has at its start, only when it has one."""
        row = self.scripts.get(script_path(self.query_one("#scripts", Panel).current()))
        text = actions.script.about(Path(row["path"])) if row else ""
        box = self.query_one("#about")
        box.set_class(bool(text), "described")
        if text:
            box.border_title = Content(f"About {self._script_name(row)}")
            box.query_one(Static).update(text)
            box.scroll_home(animate=False)

    def show_pipelines(self):
        """The pipelines of the project, how each ended last, and the steps of the highlighted one."""
        panel = self.query_one("#pipelines", Panel)
        try:
            rows = actions.pipeline.list_all(self.ctx)
        except FamiliarError as e:  # no project: the panel of the commands has told it to the log
            rows, note = [], str(e)
        else:
            none = self.ctx.project.pipelines is None
            note = 'no pipelines: pipelines = "pipelines.toml" in [project] of familiar.toml' if none else (
                "" if rows else "no pipelines")
        self.pipelines = {row["name"]: row for row in rows}
        panel.show(pipeline_rows(rows), note)
        self.show_steps()

    def show_steps(self):
        """Under the pipelines: the steps of the highlighted one."""
        row = self.pipelines.get(self.query_one("#pipelines", Panel).current())
        panel = self.query_one("#steps", Panel)
        panel.border_title = Content(f"Steps of {row['name']}" if row else "Steps")
        panel.show(step_rows(row) if row else [])

    def action_next_panel(self):
        self.action_show_panel(SIDES[(SIDES.index(self.side) + 1) % len(SIDES)])

    def action_show_panel(self, name):
        """The right side: the commands with their variants, the scripts, or the pipelines with their steps; r, R, d
        and Enter work on it."""
        self.side = name
        for side in SIDES:
            self.query_one("#right").set_class(side == name, side)
        self.query_one(f"#{name}", Panel).query_one("DataTable").focus()

    def show_variants(self, name):
        """The variants of the command name (None: no command), with what is built or ready."""
        if not self.is_running:  # the app closes
            return
        panel = self.query_one("#variants", Panel)
        panel.border_title = f"Variants of {name}" if name else "Variants"
        if name is None:
            panel.show([], "")
            return
        try:
            command, kind, rows = actions.run.variants(self.ctx, name)
        except FamiliarError as e:
            self._failed("variants", e)
            panel.show([], str(e))
            return
        panel.show(*variant_rows(command, kind, rows))

    def on_data_table_row_highlighted(self, event):
        if event.data_table.parent.id == "commands":  # a heading never comes here: the panel stops it
            self.show_variants(event.data_table.parent.current())
        elif event.data_table.parent.id == "scripts" and self.is_running:
            self.show_about()
        elif event.data_table.parent.id == "pipelines" and self.is_running:
            self.show_steps()

    def action_refresh(self):
        self.refresh_panels()

    # --- the details of a board, its note --------------------------------------------------------------------------

    def on_panel_opened(self, event):
        if event.panel.id == "boards":
            self.show_board(event.key)
        elif event.panel.id == "commands":
            self.show_command(event.key)
        elif event.panel.id == "scripts":
            self.show_script(script_path(event.key))
        elif event.panel.id in ("pipelines", "steps"):  # a step: the pipeline it is of
            self.show_pipeline(self.query_one("#pipelines", Panel).current())

    def show_pipeline(self, name):
        """What the steps of the pipeline run, and its history in this project."""
        try:
            data = actions.pipeline.details(self.ctx, name)
            runs = actions.pipeline_history.show(self.ctx, name, last=None)
        except FamiliarError as e:
            self._failed("pipeline details", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        self.push_screen(InfoScreen(f"pipeline {name}", pipeline_sections(data, runs), tabs=True))

    def show_script(self, path):
        row = self.scripts[path]
        try:
            planned = actions.script.plan(self.ctx, f"{row['folder']}/{row['name']}")
        except FamiliarError as e:  # e.g. not executable
            self._failed("script details", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        self.push_screen(InfoScreen(f"script {self._script_name(row)}", script_details(row, planned)))

    def show_command(self, name):
        """What the command runs and where the paths it uses are (its scripts, its builds)."""
        try:
            data = actions.run.command(self.ctx, name)
        except FamiliarError as e:
            self._failed("command details", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        self.push_screen(InfoScreen(f"command {name}", command_sections(data)))

    def show_board(self, key):
        """The details of the board key (a name, or the port of an unknown board): Set role, Edit note, Rename
        and Remove for a board of the collection, Add board for an unknown one that presents itself."""
        try:
            data = actions.board.details(self.ctx, key)
        except FamiliarError as e:
            self._failed("board details", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        name = data["board"]

        def answered(choice):
            if choice == "edit":
                self.push_screen(NoteScreen(name, data["note"] or ""), lambda text: self._save_note(name, text))
            elif choice == "role":
                self.push_screen(RoleScreen(name, self._roles(), data["role"]), lambda role: self._set_role(name, role))
            elif choice == "extra":
                if not [r for r in self._roles() if r != data["role"]]:
                    self.notify("no other roles defined: add one first (Roles, Add a role)", severity="warning")
                    return
                self.push_screen(ExtraRolesScreen(name, self._roles(), data["role"], data["extra_roles"]),
                                 lambda chosen: self._set_extra_roles(name, data["extra_roles"], chosen))
            elif choice == "add":
                self._add_board(data["port"])
            elif choice == "rename":
                self.push_screen(RenameScreen(name), lambda new: self._rename_board(name, new))
            elif choice == "remove":
                self._remove_board(name)

        def reveal():
            try:
                shown = actions.board.details(self.ctx, key, show_id=True)
            except FamiliarError as e:
                self._failed("board id", e)
                self.notify(str(e), severity="error", timeout=10)
                return None
            return board_sections(shown)

        title = f"board {name}" if name else f"board on {data['port']}"
        can_show = data["has_id"] and data["id"] is None
        if name:
            buttons = [("role", "Set role")] + ([("extra", "Extra roles")] if data["role"] else []) + [
                ("edit", "Edit note"), ("rename", "Rename"), ("remove", "Remove")]
        else:
            buttons = [("add", "Add board")] if presents_itself(data) else []
        self.push_screen(BoardScreen(title, board_sections(data), buttons,
                                     reveal if can_show else None, (lambda: self._history(name)) if name else None),
                         answered)

    def action_board_history(self):
        key = self.query_one("#boards", Panel).current()
        if key is None or key.startswith("/"):
            self.notify("only a board of your collection has a history", severity="warning")
            return
        self._history(key)

    def action_history(self):
        """familiar board history, of every board, and familiar pipeline history, of this project."""
        self._history(None)

    def _history(self, name):
        try:
            events = actions.history.show(self.ctx, name, last=None)
            runs = (actions.pipeline_history.show(self.ctx, last=None) if name is None and self.ctx.project is not None
                    else None)
        except FamiliarError as e:
            self._failed("board history", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        self.push_screen(history_screen(events, actions.history.project_name(self.ctx), name, runs))

    def _roles(self):
        """The roles defined, of the project and of the profile, {name: what it means}; empty: any name."""
        return actions.board.allowed_roles(self.ctx)

    def action_add_board(self):
        key = self.query_one("#boards", Panel).current()
        if key is None:
            self.notify("no board to add", severity="warning")
            return
        if not key.startswith("/"):
            self.notify(f"board '{key}' is in your collection already", severity="warning")
            return
        try:
            data = actions.board.details(self.ctx, key)
        except FamiliarError as e:
            self.notify(str(e), severity="error", timeout=10)
            return
        if not presents_itself(data):
            self.notify(f"the board on {key} does not present itself: add it in the command line, "
                        f"familiar board add NAME --port {key} --id ID", severity="warning", timeout=10)
            return
        self._add_board(key)

    def _add_board(self, port):
        def answered(found):
            if found is None:  # Esc, Cancel
                return
            name, role = found
            if role == NEW_ROLE:
                self._new_role(lambda new, meaning: add(name, new, meaning))
            else:
                add(name, role)

        def add(name, role, meaning=None):
            def action(ctx):
                if role:
                    boards.check_name(role, "role")  # before it is added: a wrong role adds nothing
                if meaning is not None:  # a new role: defined first, so a wrong one adds nothing
                    actions.board.add_role(ctx, role, meaning)
                data = actions.board.add(ctx, name, port=port)
                if role:
                    actions.board.set_role(ctx, name, role)
                return data

            def done(data):
                self.notify(f"board '{data['name']}' added ({data['type']})" + (f", role {role}" if role else ""))
                self.refresh_boards()

            self.work("board add", action, done)

        self.push_screen(AddBoardScreen(port, self._roles()), answered)

    def _new_role(self, then):
        """The dialog of a new role; then(name, what it means) after Save (the caller defines it, in its worker)."""
        def answered(found):
            if found is not None:  # Esc, Cancel: nothing
                then(*found)

        self.push_screen(RoleDefScreen(f"a new role in profile {self.ctx.profile}"), answered)

    def action_remove_board(self):
        key = self.query_one("#boards", Panel).current()
        if key is None or key.startswith("/"):
            self.notify("no board of your collection is highlighted", severity="warning")
            return
        self._remove_board(key)

    def _rename_board(self, old, new):
        """The new name from the dialog; the board stays highlighted under it, so the next action is on it too."""
        new = (new or old).strip()  # Esc, Cancel or an empty field: the name stays as it was
        if not new or new == old:
            return

        def done(data):
            options = self.last_options.pop(("monitor", old), None)
            if options is not None:
                self.last_options["monitor", new] = options
            self.notify(f"board '{data['old']}' is now '{data['new']}' (its roles in every profile too)")
            self.refresh_boards()
            self.query_one("#boards", Panel).choose(new)
            self.show_board(new)

        self.work("board rename", lambda ctx: actions.board.rename(ctx, old, new), done)

    def _remove_board(self, name):
        """Remove a board from the collection: the core asks first (No has the focus)."""
        def done(data):
            self.notify(f"board '{data['name']}' removed")
            self.refresh_boards()

        self.work("board remove", lambda ctx: actions.board.remove(ctx, name), done)

    def _set_role(self, name, role, meaning=None):
        """The role chosen for a board; NEW_ROLE: the dialog of a new role first, then it is defined and given."""
        if role is None:  # Esc: the role stays as it was
            return
        if role == NEW_ROLE:
            self._new_role(lambda new, what: self._set_role(name, new, what))
            return

        def action(ctx):
            if meaning is not None:
                actions.board.add_role(ctx, role, meaning)
            return actions.board.set_role(ctx, name, role or None, clear=not role)

        def done(data):
            self.notify(f"board '{name}' " + (f"is {data['role']}" if data["role"] else "has no role") +
                        f" in profile {self.ctx.profile}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board role", action, done)

    def _set_extra_roles(self, name, current, chosen):
        """The extra roles chosen in the dialog: the ones taken away go first, then the new ones, by the core."""
        if chosen is None:  # Esc, Cancel: they stay as they were
            return

        def action(ctx):
            data = None
            for role in [r for r in current if r not in chosen]:
                data = actions.board.remove_extra(ctx, name, role)
            for role in [r for r in chosen if r not in current]:
                data = actions.board.add_extra(ctx, name, role)
            return data or {"name": name, "role": actions.board.role_of(ctx, name),
                            "extra_roles": actions.board.extra_roles_of(ctx, name)}

        def done(data):
            extra = ", ".join(data["extra_roles"]) or "none"
            self.notify(f"board '{name}' is {data['role']} in profile {self.ctx.profile}, extra roles: {extra}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board extra roles", action, done)

    def action_roles(self):
        """The roles and the boards with each, in this profile (familiar role list)."""
        try:
            rows = actions.board.roles(self.ctx)
        except FamiliarError as e:
            self._failed("role list", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        self.push_screen(InfoScreen(f"roles of the boards in profile {self.ctx.profile}",
                                    self._role_rows(rows) or [actions.board.no_roles(self.ctx.profile)]))

    def _role_rows(self, roles):
        file = self.ctx.project.path.name if self.ctx.project else None
        shown = []
        for row in roles:
            meaning, parts = actions.board.role_about(row, file, self.ctx.profile)
            shown.append(Row(row["name"], meaning or None, "\n".join(parts), "name" if row["allowed"] else "warning"))
        return shown

    def action_project(self):
        """familiar project: the card of the project, a tab for each part of it."""
        def opened(name):
            self.push_screen(InfoScreen(f"device {name}", device_sections(actions.project.device(self.ctx, name))))

        try:
            data = actions.project.show(self.ctx)
        except FamiliarError as e:
            self._failed("project", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        notes = None
        if data["notes"]:
            try:
                notes = "\n".join(actions.project.text_lines(actions.project.notes(self.ctx)))
            except FamiliarError:  # the card has the warning
                pass
        self.push_screen(ProjectScreen(f"project {data['name']}",
                                       project_sections(data, self._role_rows(data["roles"]), notes), opened))

    def action_project_create(self):
        """familiar config init; then this TUI uses the new file, or, when it works with another one, the question
        whether to create a profile for it."""
        self._ask_new_project(tilde(self.ctx.cwd))

    def _ask_new_project(self, typed):
        def answered(folder):
            if folder is None:  # Esc, Cancel
                return
            self.ctx.log.info("tui: config init")
            try:
                data = actions.config.init(self.ctx, folder)
            except FamiliarError as e:
                self._failed("config init", e)
                self.notify(str(e), severity="error", timeout=10)
                self._ask_new_project(folder)  # what was typed is there to correct
                return
            path = Path(data["file"])
            self.notify(f"created: {tilde(path)}")
            if self.ctx.project is None and config.find_project_file(self.ctx.cwd) == path:
                self._read_again("use the new configuration")
                return
            using = f"works with {tilde(self.ctx.project_path)}" if self.ctx.project_path else "was started elsewhere"
            name = re.sub(r"[^A-Za-z0-9_-]+", "-", path.parent.name).strip("-")
            self.push_screen(
                ConfirmScreen("Create a profile for the new configuration?",
                              (f"created: {tilde(path)}",
                               f"This TUI {using}: a profile of its own opens the new one.")),
                lambda yes: self._ask_profile((name, tilde(path.parent), tilde(path))) if yes else None)

        self.push_screen(NewProjectScreen(typed), answered)

    def action_role_add(self):
        def add(name, meaning):
            self.work("role add", lambda ctx: actions.board.add_role(ctx, name, meaning),
                      lambda data: self.notify(f"role '{data['name']}' added in profile {self.ctx.profile}"))

        self._new_role(add)

    def _own_role(self, question, then):
        """Choose a role defined in this profile (those of the project change in its file), then then(name)."""
        own = list(profiles.defined_roles(self.ctx.profile))
        if not own:
            self.notify(f"no roles of your own in profile {self.ctx.profile}: add one (Roles, Add a role); the roles "
                        "of the project change in its file", severity="warning", timeout=10)
            return
        self.push_screen(ChooseScreen(question, own), lambda index: index is not None and then(own[index]))

    def action_role_help(self):
        def chosen(name):
            def answered(found):
                if found is None:
                    return
                def done(data):
                    self.notify(f"role '{name}': " + (data["help"] or "(what it means is not said)"))

                self.work("role help", lambda ctx: actions.board.set_role_help(ctx, name, found[1]), done)

            meaning = profiles.defined_roles(self.ctx.profile).get(name, "")
            self.push_screen(RoleDefScreen(f"what role {name} means", name, meaning), answered)

        self._own_role("Which role?", chosen)

    def action_role_remove(self):
        def chosen(name):
            self.work("role remove", lambda ctx: actions.board.remove_role(ctx, name),
                      lambda data: self.notify(f"role '{name}' removed from profile {self.ctx.profile}"))

        self._own_role("Remove which role?", chosen)

    def _save_note(self, name, text):
        if text is None:  # Esc, Cancel: the note stays as it was
            return
        text = text.strip()

        def done(data):
            self.notify(f"board '{name}' {'has a new note' if data['note'] else 'has no note'}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board note", lambda ctx: actions.board.set_note(ctx, name, text or None, clear=not text), done)

    def on_button_pressed(self, event):
        key = (event.button.id or "").removeprefix("menu-")
        for name, _, items in MENUS:
            if name == key:
                self.push_screen(MenuScreen(items, event.button.region.x), self._chosen)

    def _chosen(self, action):
        if action:
            self.call_later(self.run_action, action)

    def work(self, name, action, done, here=None, stoppable=False):
        """Run action(ctx) in a worker thread, with its own TuiUi (name; here and stoppable: see TuiUi); done(result)
        on the app thread. Several actions at once, but not the same one twice."""
        if any(ui.name == name for ui in self.running):
            self.notify(f"{name} is running: wait until it ends", severity="warning")
            return
        ui = TuiUi(self, name, here, stoppable)
        ctx = dataclasses.replace(self.ctx, ui=ui)
        self.running.append(ui)
        self.ctx.log.info("tui: %s", name)

        def job():
            error = None
            try:
                result = action(ctx)
            except FamiliarError as e:
                self._failed(name, e)
                error = e
            finally:
                self._release(ui)
            if error is not None:
                self.from_thread(self._ended, ui, None, (str(error), "error"))
            else:
                self.from_thread(self._ended, ui, lambda: done(result), None)

        self.run_worker(job, thread=True)  # anything but a FamiliarError is a bug: the app ends and shows it

    def from_thread(self, callback, *args):
        """call_from_thread, unless the app has closed meanwhile (then nothing is shown any more)."""
        try:
            return self.call_from_thread(callback, *args)
        except RuntimeError:
            return None

    def _ended(self, ui, then, error):
        if ui in self.running:
            self.running.remove(ui)
        if error:
            self.notify(error[0], severity=error[1], timeout=10)
        if then:
            then()
        self.refresh_boards()  # its port is free now

    # --- the ports of the actions of this TUI ----------------------------------------------------------------------

    def port_users(self, device, ui):
        """[(name, stoppable)] of the action of this TUI that uses device, if it is not ui."""
        with self.port_lock:
            other = self.taken.get(device)
        return [] if other is None or other is ui else [(other.name, other.stoppable)]

    def take_port(self, device, ui, stop):
        """device is used by ui from now on; the action that uses it is stopped first if its name is in stop (the user
        said yes), and waited for. Called from the worker of ui. The names stopped."""
        stopped, deadline = [], time.monotonic() + TAKE_WAIT_S
        while True:
            with self.port_lock:
                other = self.taken.get(device)
                if other is None or other is ui:
                    self.taken[device] = ui
                    break
                if other.name not in stop:
                    raise FamiliarError(f"port {device} is in use here by {other.name}: wait until it ends")
                other.stop.set()
                if other.name not in stopped:
                    stopped.append(other.name)
            if time.monotonic() > deadline:
                raise FamiliarError(f"port {device}: {other.name} did not stop: nothing was done")
            time.sleep(WAIT_S)
        self.from_thread(self.refresh_boards)
        return stopped

    def _release(self, ui):
        with self.port_lock:
            for device in [d for d, user in self.taken.items() if user is ui]:
                del self.taken[device]

    def action_about(self):
        self.push_screen(InfoScreen("familiar", (
            "A local, configurable interface over the tools of your lab.", "",
            Row("version", __version__),
            Row("license", "Apache-2.0"),
            Row("source", "https://github.com/lispio/ImpFamiliar"),
        )))

    def action_profile(self):
        ctx, data = self.ctx, actions.profile.show(self.ctx)
        self.push_screen(InfoScreen(f"profile {data['name']}", (
            Section("PROFILE", (Row("chosen by", ctx.chosen_by), Row("file", data["file"]),
                                Row("log", log.path_of(ctx.profile)))),
            Section("PROJECT", (Row("folder", data["project"]),
                                Row("configuration", ctx.project_path or "none found"))),
            Section("PATHS OF THE PROFILE", tuple(Row(name, folder) for name, folder in data["paths"].items())
                    or ("none: those of the project are used",)),
        )))

    def action_profile_path(self):
        """A folder of [paths] in the profile of this TUI; the commands use it at once."""
        def answered(found):
            if found is None:  # Esc, Cancel
                return
            name, folder = found

            def done(data):
                self._reload_project()
                self.notify(f"profile {data['profile']}: " +
                            (f"{data['name']} = {data['path']}" if data["path"] else f"no path {data['name']}"))

            self.work("profile path", lambda ctx: actions.profile.set_path(ctx, name, folder or None,
                                                                           clear=not folder), done)

        self.push_screen(PathScreen(self.ctx.profile, self.ctx.profile_data.get("paths", {})), answered)

    def _reload_project(self):
        """The project configuration again, with the [paths] of the profile as they are now (the --config and the
        --path of the start stay)."""
        ctx = self.ctx
        try:
            data = profiles.load(ctx.profile)
            proj = (project.load(ctx.project_path, data.get("paths"), ctx.flag_paths, ctx.cwd) if ctx.project_path
                    else None)
        except FamiliarError as e:
            self._failed("project reload", e)
            self.notify(str(e), severity="error", timeout=10)
            return
        self.ctx = dataclasses.replace(ctx, profile_data=data, project=proj)
        self.refresh_panels()

    def action_switch_profile(self):
        """Another profile for this TUI only (a profile is never switched for other runs): its project, its roles,
        its log. Not while an action runs: it works with the profile it started with."""
        if self.running:
            self.notify(f"{self.busy} is running: switch the profile when it ends", severity="warning")
            return
        names = [row["name"] for row in actions.profile.list_all(self.ctx)]
        shown = [f"{name}  (in use)" if name == self.ctx.profile else name for name in names]

        def answered(index):
            if index is not None and names[index] != self.ctx.profile:
                self._switch_to(names[index])

        self.push_screen(ChooseScreen("Switch to the profile:", shown), answered)

    def action_profile_create(self):
        """familiar profile create; then the question whether this TUI switches to the new profile."""
        self._ask_profile()

    def _ask_profile(self, *values):
        def answered(found):
            if found is None:  # Esc, Cancel
                return
            name, folder, file = found
            self.ctx.log.info("tui: profile create")
            try:
                actions.profile.create(self.ctx, name, folder or None, file or None)
            except FamiliarError as e:
                self._failed("profile create", e)
                self.notify(str(e), severity="error", timeout=10)
                self._ask_profile(found)  # what was typed is there to correct
                return
            if self.running:
                self.notify(f"profile '{name}' created; {self.busy} is running: switch to it when it ends (p)")
                return
            self.notify(f"profile '{name}' created")
            self.push_screen(ConfirmScreen(f"Switch this TUI to profile {name}?"),
                             lambda yes: self._switch_to(name) if yes else None)

        self.push_screen(ProfileScreen(*values), answered)

    def _open(self, options, chosen_by):
        """A new Context, as a run of the command line opens it (every file read again), for this TUI."""
        new = context.open_context(options, cwd=self.ctx.cwd)
        new = dataclasses.replace(new, chosen_by=chosen_by)
        new.ui = TuiUi(self, "familiar")
        return new

    def _use(self, new):
        """The TUI works with the Context new from now on: the panels, the profile in the menu bar."""
        old = self.ctx
        # the log of the start is closed by the command line; a profile opened again has the same log already
        if old.log is not self.started_log and old.log is not new.log:
            log.close(old.log)
        self.ctx, self.boards_error = new, None
        self.query_one("#where", Static).update(f"profile {new.profile}")
        self.refresh_panels()

    def _read_again(self, what):
        """Every configuration file read again, as a run of the command line reads them (the profile of now, its
        project configuration, the --path of the start), and used by the TUI at once. False when an action runs (it
        works with the configuration it started with) or a file is wrong: the error in a dialog, the TUI goes on
        with what it had."""
        if self.running:
            self.notify(f"{self.busy} is running: {what} when it ends", severity="warning")
            return False
        ctx = self.ctx
        options = context.Options(ctx.profile, str(ctx.project_path) if ctx.project_path else None,
                                  [f"{name}={value}" for name, value in (ctx.flag_paths or {}).items()], ctx.debug)
        try:
            new = self._open(options, ctx.chosen_by)
        except FamiliarError as e:
            self._failed(what, e)
            self.push_screen(InfoScreen(what, (Row("problem", e, kind="problem"), "",
                                               "the TUI goes on with the configuration it had")))
            return False
        self._use(new)
        return True

    def action_config_check(self):
        """familiar config check: the files read again, then what they give."""
        if self._read_again("check the configuration"):
            data = actions.config.check(self.ctx)
            files = [Row("profile", data["profile"], f"chosen by {data['chosen_by']}"),
                     Row("profile file", data["profile_file"]),
                     Row("user config", data["user_config"] or "none, defaults used"),
                     Row("mode", data["mode"], "a bare familiar opens it"),
                     Row("project config", data["project_config"] or "none found",
                         None if data["project_config"] else "familiar.toml here or above, or --config FILE")]
            sections = [Section("Files", files)]
            if data["project_config"]:
                trusted = data["project_trusted"]
                files.append(Row("trusted", "yes" if trusted else "no", None if trusted else
                                 "asked before the first run; Profile, Trust the configuration"))
                if data["pipelines_config"]:
                    files.append(Row("pipelines", data["pipelines_config"]))
                    files.append(Row("trusted", "yes" if data["pipelines_trusted"] else "no"))
                sections.append(Section("Paths", tuple(Row(name, entry["path"], f"from {entry['from']}")
                                                       for name, entry in data["paths"].items())))
            self.push_screen(InfoScreen("configuration", sections, end=("configuration OK", "ok"), tabs=True))

    def action_doctor(self):
        """familiar doctor: the files read again, then every check (in the background: it reads the ports)."""
        if self._read_again("run the doctor"):
            def done(found):
                rows = [Row(f.status, f.message, f.hint if f.status != "ok" else None, f.status) for f in found]
                worst = next((s for s in ("problem", "warning") if any(f.status == s for f in found)), "ok")
                self.push_screen(InfoScreen("doctor", rows, end=(actions.doctor.summary(found), worst)))

            self.work("doctor", actions.doctor.check, done)

    def _switch_to(self, name):
        old = self.ctx
        try:
            new = self._open(context.Options(profile=name, debug=old.debug), "switched in the TUI")
        except FamiliarError as e:
            self._failed("profile switch", e)
            self.notify(f"profile {name}: {e}", severity="error", timeout=10)
            return
        old.log.info("tui: profile switched to %s", name)
        new.log.info("tui: profile switched from %s", old.profile)
        self._use(new)
        self.notify(f"profile {name}" + ("" if new.project_path else ": no project configuration found"))

    def action_outputs(self):
        """familiar output list and output remove: the outputs that exist, to tick; the core asks before it removes
        them. Not while a command runs (a build may write there now); a monitor does not matter."""
        runs = ", ".join(ui.name for ui in self.running if not ui.stoppable)
        if runs:
            self.notify(f"{runs} is running: see the outputs when it ends", severity="warning")
            return

        def listed(rows):
            if not rows:
                self.notify("no outputs")
                return
            lines = [actions.output.line(self.ctx.project, row) for row in rows]
            self.push_screen(OutputsScreen(lines),
                             lambda chosen: self._remove_outputs([rows[i] for i in chosen or ()]))

        self.work("output list", actions.output.list_all, listed)  # in the background: it adds up the sizes

    def _remove_outputs(self, rows):
        if not rows:  # Esc, Close
            return

        def action(ctx):
            try:
                return actions.output.remove(ctx, rows)
            finally:
                self.from_thread(self.refresh_panels)  # what is built now, also when only some could be removed

        def done(removed):
            self.notify(f"removed {len(removed)} folder(s), {actions.output.mib(sum(r['size'] for r in removed))}")

        self.work("output remove", action, done)

    def _script(self):
        """The row of the highlighted script, or None (and it is told)."""
        row = self.scripts.get(script_path(self.query_one("#scripts", Panel).current()))
        if row is None:
            self.notify("no script to run", severity="warning")
        return row

    def _script_name(self, row):
        """The name of a script for the user: with its folder when there are several."""
        several = len({r["folder"] for r in self.scripts.values()}) > 1
        return f"{row['folder']}/{row['name']}" if several else row["name"]

    def _script_options(self, row):
        """R on a script: its options in a dialog (with those of its last time), then Run or Dry run."""
        def answered(answer):
            if answer is not None:
                self.last_options["script", row["path"]] = answer["fields"]
                self._run_script(row, answer["how"] == "dry", answer["extra"], answer["save"], answer["duration"],
                                 answer["duration_text"])

        self.push_screen(OptionsScreen(f"run script {self._script_name(row)} with options", self._save_folder(),
                                       self.last_options.get(("script", row["path"])), args=True, script=True),
                         answered)

    def _run_script(self, row, dry, extra=None, save=None, duration=None, duration_text=None):
        """Run (or dry run) a script; the rest as in _start."""
        name = self._script_name(row)
        title = f"script {name}" + (f" -- {shlex.join(extra)}" if extra else "")

        def action(ctx):
            planned = actions.script.plan(ctx, f"{row['folder']}/{row['name']}", extra)
            if dry:
                return self._dry_tab(ctx, title, planned.cwd, [planned.step])
            return self._run_tab(ctx, title, planned.path.name,
                                 lambda: actions.script.run(ctx, planned, save, duration, duration_text))

        self.work(f"{'dry run ' if dry else ''}script {name}", action, self._run_ended)

    def _run_pipeline(self, dry):
        """Run (or dry run) the highlighted pipeline: every step in one tab."""
        name = self.query_one("#pipelines", Panel).current()
        if name is None:
            self.notify("no pipeline to run", severity="warning")
            return
        title = f"pipeline {name}"

        def action(ctx):
            planned = actions.pipeline.plan(ctx, name)
            if dry:
                data = actions.pipeline.dry_run(ctx, planned)
                out = self.from_thread(self._new_output, ctx.ui, f"dry run: {title}")
                for line in actions.pipeline.lines(data):
                    out.line(line)
                return out, "error" if data["problems"] else "ok"

            def run():
                result = actions.pipeline.run(ctx, planned)
                for line in actions.pipeline.summary(result):
                    ctx.ui.output.line(line)
                return runner.Result(result["status"])

            return self._run_tab(ctx, title, title, run)

        self.work(f"{'dry run ' if dry else ''}{title}", action, self._run_ended, here="pipeline")

    def action_trust(self):
        def done(result):
            data, already = result
            self.notify(actions.config.trust_text(data, already))

        self.work("trust", actions.config.trust, done)

    def action_keys(self):
        self.push_screen(InfoScreen("keys", KEYS, tabs=True))

    # --- the outputs: tabs or tiles -------------------------------------------------------------------------------

    async def _new_output(self, ui, title):
        """A new Output of the action of ui, shown and chosen at once; its TabOutput (ui.output too)."""
        self.outputs_made += 1
        output = Output(self.outputs_made, title, ui)
        self.outputs.append(output)
        self.query_one("#outputs").display = True
        if self.view == "tabs":
            await self.query_one("#tabs", TabbedContent).add_pane(OutputPane(output))
        else:
            await self.query_one("#tiles", Grid).mount(Tile(output))
        self.select_output(output)
        ui.output = TabOutput(self, output)
        return ui.output

    def _mark(self, output, state):
        output.state = state
        for pane in self.query(OutputPane):
            if pane.output is output:
                self.query_one("#tabs", TabbedContent).get_tab(pane.id).label = output.mark
        for tile in self.query(Tile):
            if tile.output is output:
                tile.border_title = output.mark

    def select_output(self, output):
        """The tab or tile of output is the one chosen: s, x and z work on it."""
        if output not in self.outputs:  # a focus that comes late, of one closed meanwhile
            return
        self.selected = output
        for tile in self.query(Tile):
            tile.set_class(tile.output is output, "chosen")
        for tabs in self.query("#tabs").results(TabbedContent):
            if tabs.active != output.id:
                tabs.active = output.id

    def on_tabbed_content_tab_activated(self, event):
        output = getattr(event.pane, "output", None)
        if output is not None:
            self.selected = output

    async def _show_outputs(self):
        """Show every Output again, in the view of the moment (their lines stay)."""
        box = self.query_one("#outputs")
        await box.remove_children()
        if self.view == "tabs":
            tabs = TabbedContent(id="tabs")
            await box.mount(tabs)
            for output in self.outputs:
                await tabs.add_pane(OutputPane(output))
        else:
            await box.mount(Grid(*(Tile(output) for output in self.outputs), id="tiles"))
        box.display = bool(self.outputs)
        if self.selected is not None:
            self.select_output(self.selected)

    async def action_view_toggle(self):
        self.view = "tiles" if self.view == "tabs" else "tabs"
        await self._show_outputs()
        self.notify(f"the outputs as {self.view}")

    def check_action(self, action, parameters):
        """A key that works on a highlighted row does nothing, and is not in the footer, while the panels are hidden:
        nobody sees which board or command it would take."""
        return not (self.zoomed and action in PANEL_ACTIONS)

    def action_zoom(self):
        if self.selected is None:
            self.notify("no output to zoom", severity="warning")
            return
        self._zoom(not self.zoomed)

    def _zoom(self, on):
        """The output chosen in the whole window (a tile alone, or the tabs), or everything as before. Nothing is
        closed or built again: every action goes on, its lines too."""
        if on:
            self.before_zoom = self.focused
        self.zoomed = on
        self.query_one("#panels").display = not on
        self.query_one("#outputs").set_class(on, "zoomed")
        if not on and self.before_zoom is not None and self.before_zoom.is_attached:
            self.before_zoom.focus()
        elif on and self.selected.log is not None:
            self.selected.log.focus()  # the arrows and Page Up scroll it
        self.refresh_bindings()

    # --- runs ------------------------------------------------------------------------------------------------------

    def _highlighted(self):
        """(command, variant, board, port) as highlighted; the board only for a command that works on one."""
        command = self.query_one("#commands", Panel).current()
        if command is None:
            return None
        variant = self.query_one("#variants", Panel).current()
        board = port = None
        if self.ctx.project.commands[command].board:
            key = self.query_one("#boards", Panel).current()
            board, port = (None, key) if key and key.startswith("/") else (key, None)
        return command, variant, board, port

    def _start(self, dry, extra=None, save=None, duration=None, duration_text=None):
        """Run (or dry run) what is highlighted; extra: the arguments after -- (None: there was no --); save,
        duration: as --save and --duration (a dry run runs nothing, so it saves nothing)."""
        found = self._highlighted()
        if found is None:
            self.notify("no command to run", severity="warning")
            return
        command, variant, board, port = found
        name = " ".join(x for x in ("dry run" if dry else "run", command, variant) if x)
        if board or port:
            name += f" on {board or port}"

        def action(ctx):
            planned = actions.run.plan(ctx, command, variant, board, None, port, extra)
            title = planned.label + (f" -- {shlex.join(extra)}".rstrip() if extra is not None else "")
            title += f" · {planned.target.describe()}" if planned.target else ""
            if dry:
                data = actions.run.dry_run(ctx, planned)
                where = f" (board: {data['board']})" if data["board"] else ""
                return self._dry_tab(ctx, title, data["workdir"] + where, data["steps"])
            return self._run_tab(ctx, title, planned.label,
                                 lambda: actions.run.run(ctx, planned, save, duration, duration_text))

        self.work(name, action, self._run_ended, here=command)

    def _dry_tab(self, ctx, title, where, steps):
        """What would run, in a new tab; (its TabOutput, state). From the worker of the action."""
        out = self.from_thread(self._new_output, ctx.ui, f"dry run: {title}")
        for line in [f"in {where}:"] + [f"  {project.show(step)}" for step in steps]:
            out.line(line)
        return out, "ok"

    def _run_tab(self, ctx, title, label, run):
        """run() (it gives a runner.Result) with its output in a new tab; (its TabOutput, state). From the worker."""
        out = self.from_thread(self._new_output, ctx.ui, title)
        try:
            result = run()
        except FamiliarError as e:
            out.note(f"familiar: {e}")
            self.from_thread(self._mark, out.output, "error")
            raise
        if result.status == "ok":
            out.note(f"familiar: {label}: done")
        return out, result.status

    def _run_ended(self, result):
        out, state = result
        self._mark(out.output, state)
        self.refresh_panels()  # what is built now

    def action_run(self):
        self._run_shown(dry=False)

    def action_dry_run(self):
        self._run_shown(dry=True)

    def _run_shown(self, dry):
        """r, d: the highlighted row of the panel shown, a command, a script or a pipeline."""
        if self.side == "commands":
            self._start(dry)
        elif self.side == "pipelines":
            self._run_pipeline(dry)
        else:
            row = self._script()
            if row is not None:
                self._run_script(row, dry)

    def _save_folder(self):
        """Where a save without a file goes, with ~ for the home folder."""
        folder, home = str(actions.running.save_folder(self.ctx)), str(Path.home())
        return "~" + folder[len(home):] if folder.startswith(home + "/") else folder

    def action_run_options(self):
        """R: the options of a run in a dialog (with those of the last time of the command), then Run or Dry run."""
        if self.side == "pipelines":
            self.notify("a pipeline has no options here: they are in its file", severity="warning")
            return
        if self.side == "scripts":
            row = self._script()
            if row is not None:
                self._script_options(row)
            return
        found = self._highlighted()
        if found is None:
            self.notify("no command to run", severity="warning")
            return
        command = found[0]
        takes = self.ctx.project.commands[command].args

        def chosen(answer):
            if answer is not None:
                self.last_options["run", command] = answer["fields"]
                self._start(answer["how"] == "dry", answer["extra"], answer["save"], answer["duration"],
                            answer["duration_text"])

        self.push_screen(OptionsScreen(f"run {command} with options", self._save_folder(),
                                       self.last_options.get(("run", command)), takes), chosen)

    def _monitor(self, reset, save=None, duration=None, duration_text=None):
        """The monitor of the highlighted board; save, duration: as --save and --duration."""
        key = self.query_one("#boards", Panel).current()
        if key is None:
            self.notify("no board to monitor", severity="warning")
            return
        board, port = (None, key) if key.startswith("/") else (key, None)

        def action(ctx):
            out = self.from_thread(self._new_output, ctx.ui, f"monitor {key}")
            try:
                status = actions.monitor.watch(ctx, board, None, port, reset=reset, save=save, duration=duration,
                                               duration_text=duration_text)
            except FamiliarError as e:
                out.note(f"familiar: {e}")
                self.from_thread(self._mark, out.output, "error")
                raise
            finally:
                out.close()
            if status == "interrupted":
                out.note(f"familiar: monitor ended ({ctx.ui.stop_key})")
            return out, status

        def done(result):
            out, state = result
            self._mark(out.output, state)

        self.work(f"monitor {key}", action, done, here="monitor", stoppable=True)

    def action_monitor(self):
        self._monitor(reset=False)

    def action_monitor_reset(self):
        self._monitor(reset=True)

    def action_monitor_options(self):
        """o: the options of a monitor in a dialog (with those of the last time of the board), then the monitor."""
        key = self.query_one("#boards", Panel).current()
        if key is None:
            self.notify("no board to monitor", severity="warning")
            return

        def chosen(answer):
            if answer is not None:
                self.last_options["monitor", key] = answer["fields"]
                self._monitor(answer["reset"], answer["save"], answer["duration"], answer["duration_text"])

        self.push_screen(OptionsScreen(f"monitor {key} with options", self._save_folder(),
                                       self.last_options.get(("monitor", key)), monitor=True), chosen)

    def action_stop(self):
        output = self.selected
        if output is None or output.state != "running":
            self.notify("nothing runs in the tab or tile chosen", severity="warning")
            return
        output.ui.stop.set()
        self.notify(f"stopping {output.ui.name}")

    async def action_close_tab(self):
        output = self.selected
        if output is None:
            return
        if output.state == "running":
            self.notify(f"{output.ui.name} is running: stop it first ({output.ui.stop_key})", severity="warning")
            return
        if self.zoomed:  # the output that had the window goes: back to all of them
            self._zoom(False)
        self.outputs.remove(output)
        self.selected = None
        if self.view == "tabs":
            await self.query_one("#tabs", TabbedContent).remove_pane(output.id)
        else:
            await self.query_one(f"#tile-{output.id}", Tile).remove()
        if self.outputs:
            self.select_output(self.outputs[-1])
        else:
            self.query_one("#outputs").display = False

    async def action_quit(self):
        names = [ui.name for ui in self.running]
        if not names:
            self.exit()
            return

        def answered(yes):
            if yes:
                for ui in self.running:
                    ui.stop.set()
                self.exit()

        if len(names) == 1:
            question = f"{names[0]} is running. Stop it and quit?"
        else:
            question = f"{len(names)} actions are running ({', '.join(names)}). Stop them and quit?"
        self.push_screen(ConfirmScreen(question), answered)
