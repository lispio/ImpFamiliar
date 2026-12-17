# SPDX-License-Identifier: Apache-2.0
"""The TUI application: the top bar, the panels (the boards; the commands, the scripts or the pipelines), the tabs with
the output of the runs, and the actions it runs. The menus, the keys and the dialogs are in modules of their own.

Everything works with the mouse and with the keyboard: a click, or Tab and Enter; Esc closes a menu or a dialog.
Every action runs in its own worker thread, several at once (not the same one twice): its questions come as dialogs
(TuiUi, one dialog at a time), its errors as notifications. A port is used by one action of this TUI at a time; a
monitor gives its port to another action after a yes.
A run works on what is highlighted in the panel shown: a command, its variant, and the board (for a command with
board = true); a script; or a pipeline.
The outputs are tiles in tabs (familiar.tui.tabs): 0 to 9 show a tab; s, x and t work on the tile chosen; z gives it
the window.
"""

import dataclasses
import re
import shlex
import threading
import time
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import Footer, Static

from .. import __version__, actions, boards, config, context, log, profiles, project, runner
from ..errors import FamiliarError
from . import library
from .board import (NEW_ROLE, AddBoardScreen, BoardScreen, ExtraRolesScreen, LinkScreen, NoteScreen, PortScreen,
                    RenameScreen, RoleDefScreen, RoleScreen, board_sections, history_screen, part_options)
from .dialogs import OptionsScreen, OutputsScreen, ProfileScreen, TabNameScreen
from .paths import NEW_PATH, PathsScreen, PathScreen, path_rows
from .info import InfoScreen, Row, Section, tilde
from .keys import KEYS
from .menu import MenuScreen, TopBar
from .new_command import CommandScreen
from .new_pipeline import PipelineScreen
from .output import Output, TabOutput, Tile
from .panels import (BoardsPanel, Panel, board_key, command_rows, command_sections, is_port, script_details,
                     script_path, script_rows, variant_rows)
from .pipeline import pipeline_rows, pipeline_sections, step_rows
from .project import NewProjectScreen, ProjectScreen, device_sections, project_sections
from .tabs import FAILED, MAX_TABS, Tab
from .ui import ChooseScreen, ConfirmScreen, TuiUi

# the actions on the highlighted rows of the panels: not while the panels are hidden (a zoom, another tab)
PANEL_ACTIONS = ("run", "run_options", "dry_run", "monitor", "monitor_reset", "monitor_options", "add_board",
                 "remove_board", "next_panel", "board_history")
SIDES = ("commands", "scripts", "pipelines")  # what the right side shows, one of them (c: the next one)

TAKE_WAIT_S = 5  # how long an action waits for a monitor to give its port up
WAIT_S = 0.05


class FamiliarApp(App):
    """The TUI of one run: ctx is its Context, as for a command of the command line."""

    TITLE = "familiar"
    CSS = """
    /* here, not in TopBar: the styles of Textual for a button go before the ones of a widget */
    TopBar Button { height: 1; min-width: 0; border: none; padding: 0 1; background: $panel; }
    TopBar Button.state { color: $text-muted; text-style: none; padding: 0; }
    TopBar Button.tab { text-style: none; padding: 0; }
    TopBar Button.shown { text-style: bold; color: $text-accent; }
    TopBar Button:hover, TopBar Button:focus { background: $accent; }
    /* a button has the background of its dialog: the frame tells them apart, in the colours of the panels */
    ModalScreen Button { border: round $primary; }
    ModalScreen Button:hover, ModalScreen Button:focus { border: round $accent; }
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
    """
    BINDINGS = [("q", "quit", "Quit"), ("f1", "keys", "Keys"), ("f5", "refresh", "Refresh"), ("r", "run", "Run"),
                Binding("f2", "menu", "Menu", show=False),
                Binding("R", "run_options", "Run with options", show=False),
                Binding("o", "monitor_options", "Monitor with options", show=False),
                Binding("h", "board_history", "History of the board", show=False),
                ("d", "dry_run", "Dry run"), ("m", "monitor", "Monitor"), ("M", "monitor_reset", "Monitor+reset"),
                ("a", "add_board", "Add board"), Binding("delete", "remove_board", "Remove board", show=False),
                ("s", "stop", "Stop"), ("x", "close_output", "Close"), ("t", "move_output", "Move to tab"),
                Binding("X", "close_ended", "Close what ended", show=False),
                *(Binding(str(number), f"tab({number})", show=False) for number in range(MAX_TABS)),
                ("z", "zoom", "Zoom"), ("c", "next_panel", "Scripts/pipelines"),
                ("p", "switch_profile", "Profile")]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.ui = TuiUi(self, "familiar")  # what the app reads itself; every action has its own TuiUi
        self.started_log = ctx.log  # p switches self.ctx; this log stays the command line's to close
        self.boards_error = None  # the last error of the Boards panel: it goes to the log once, not every time
        self.connected = None  # how many boards are connected; None: not known
        self.running = []  # the TuiUi of every action that runs now
        self.dialog_lock = threading.Lock()  # one dialog of an action at a time
        self.port_lock = threading.Lock()
        self.taken = {}  # port -> the TuiUi of the action that uses it: ports.holders never names this process
        self.wanted = {}  # port -> the TuiUi of the action that waits until the monitor on it gives it up
        self.outputs_made = 0
        self.tabs = [Tab(0, "Main")]  # in the order of their numbers
        self.tab = self.tabs[0]  # the one shown
        self.zoomed = False  # the tile chosen has the whole window (z)
        self.before_hide = None  # the widget that had the focus before the panels were hidden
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
        yield TopBar()
        with Horizontal(id="panels"):
            yield BoardsPanel(id="boards")
            with Vertical(id="right"):
                yield Panel("Commands", ("Command", "Help"), id="commands")
                yield Panel("Variants", ("Variant", "State", "Help"), id="variants")
                yield Panel("Scripts", ("Script", "Help"), id="scripts")
                with VerticalScroll(id="about"):
                    yield Static(markup=False)
                yield Panel("Pipelines", ("Pipeline", "Last run", "Help"), id="pipelines")
                yield Panel("Steps", ("", "Step"), id="steps")
        with Vertical(id="outputs"):
            yield self.tab.tiles
        yield Footer()

    def on_mount(self):
        self._title_panels()
        self._show_tabs()
        self.refresh_panels()
        self.query_one("#commands", Panel).query_one("DataTable").focus()  # not the top bar: the arrows work at once
        self.set_interval(self.ctx.boards_refresh, self.refresh_boards)  # connected, busy, not connected

    def notify(self, message, *, markup=False, **options):
        """The text as it is: a path or a name in it may hold [ ]."""
        super().notify(message, markup=markup, **options)

    def _failed(self, name, error):
        """As in the command line: the kind of the error in the log, its text (paths) only with --debug."""
        self.ctx.log.error("tui: %s failed (%s)", name, type(error).__name__)
        self.ctx.log.debug("error: %s", error)

    def _tell(self, name, error):
        """An error outside the actions of work(): in the log, and to the user in a notification."""
        self._failed(name, error)
        self.notify(str(error), severity="error", timeout=10)

    def _show_state(self):
        self.query_one(TopBar).show(self.ctx.profile, actions.history.project_name(self.ctx), self.connected,
                                    len(self.running))

    # --- the panels --------------------------------------------------------------------------------------------------

    def refresh_boards(self):
        """Read the boards again: which are connected, which busy. Called by a timer and by the end of an action, so
        also while the app closes: its widgets go one by one then (a table before its panel), nothing to refresh."""
        if not self.is_running:
            return
        panel = self.query_one(BoardsPanel)
        try:
            rows = actions.board.list_all(self.ctx, all_=True)
        except FamiliarError as e:
            if str(e) != self.boards_error:
                self._failed("boards", e)
            self.boards_error, self.connected = str(e), None
            self._show_state()
            panel.show_boards([], str(e))
            return
        self.boards_error, self.connected = None, sum(1 for r in rows if r["port"])
        self._show_state()
        with self.port_lock:
            taken = dict(self.taken)
        for row in rows:
            for part in row["ports"] or [row]:  # a board without a serial port: its place
                ui = taken.get(part["port"])
                if ui is not None:
                    part["in_use"] = part["in_use"] + [f"{ui.here} here"]
                    if part is not row:
                        row["in_use"] = row["in_use"] + [f"{ui.here} here"]
        panel.show_boards(rows, "" if self.connected else "no USB serial port connected")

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
            panel.show([], f"{e}; here: the menu Settings, Paths, {NEW_PATH}, the name scripts")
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
            note = "" if rows else "no pipelines: the menu Project, New pipeline" + (
                ', or pipelines = "pipelines.toml" in [project] of familiar.toml' if none else "")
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
        panel = event.data_table.parent
        if panel is None or not self.is_running:  # the app closes: its widgets go one by one
            return
        if panel.id == "commands":  # a heading never comes here: the panel stops it
            self.show_variants(panel.current())
        elif panel.id == "scripts":
            self.show_about()
        elif panel.id == "pipelines":
            self.show_steps()

    def action_refresh(self):
        self.refresh_panels()

    # --- the details of what is highlighted: Enter, a double click; the history --------------------------------------

    def on_panel_opened(self, event):
        if event.panel.id == "boards":
            self.show_board(board_key(event.key))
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
            self._tell("pipeline details", e)
            return
        self.push_screen(InfoScreen(f"pipeline {name}", pipeline_sections(data, runs), tabs=True))

    def show_script(self, path):
        row = self.scripts[path]
        try:
            planned = actions.script.plan(self.ctx, f"{row['folder']}/{row['name']}")
        except FamiliarError as e:  # e.g. not executable
            self._tell("script details", e)
            return
        self.push_screen(InfoScreen(f"script {self._script_name(row)}", script_details(row, planned)))

    def show_command(self, name):
        """What the command runs and where the paths it uses are (its scripts, its builds)."""
        try:
            data = actions.run.command(self.ctx, name)
        except FamiliarError as e:
            self._tell("command details", e)
            return
        self.push_screen(InfoScreen(f"command {name}", command_sections(data)))

    def show_board(self, key):
        """The details of the board key (a name, or the port of an unknown board), with the buttons of what can be done
        with it: more for a board of the collection; Add board and Link with a board for an unknown one."""
        try:
            data = actions.board.details(self.ctx, key)
        except FamiliarError as e:
            self._tell("board details", e)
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
            elif choice == "link":
                self._link_device(data["port"])
            elif choice == "ports":
                self._board_ports(data)
            elif choice == "command":
                self.action_command_create("flash")
            elif choice == "rename":
                self.push_screen(RenameScreen(name), lambda new: self._rename_board(name, new))
            elif choice == "remove":
                self._remove_board(name)

        def reveal():
            try:
                shown = actions.board.details(self.ctx, key, show_id=True)
            except FamiliarError as e:
                self._tell("board id", e)
                return None
            return board_sections(shown)

        title = f"board {name}" if name else f"board on {data['port']}"
        can_show = data["has_id"] and data["id"] is None
        if name:
            buttons = [("role", "Set role")] + ([("extra", "Extra roles")] if data["role"] else []) + [
                ("edit", "Edit note"), ("rename", "Rename"), ("remove", "Remove")]
            if len(data["ports"]) > 1 or data["links"]:
                buttons.append(("ports", "Ports"))
            if self.ctx.project:
                buttons.append(("command", "New command"))
        else:
            buttons = ([("add", "Add board")] if data["types"] else []) + (
                [("link", "Link with a board")] if data["ports"] else [])
        self.push_screen(BoardScreen(title, board_sections(data), buttons,
                                     reveal if can_show else None, (lambda: self._history(name)) if name else None),
                         answered)

    def action_board_history(self):
        key = self.query_one(BoardsPanel).board()
        if key is None or is_port(key):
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
            self._tell("board history", e)
            return
        self.push_screen(history_screen(events, actions.history.project_name(self.ctx), name, runs))

    def _roles(self):
        """The roles defined, of the project and of the profile, {name: what it means}; empty: any name."""
        return actions.board.allowed_roles(self.ctx)

    # --- the boards: add, remove, rename, their roles ----------------------------------------------------------------

    def action_add_board(self):
        key = self.query_one(BoardsPanel).board()
        if key is None:
            self.notify("no board to add", severity="warning")
            return
        if not is_port(key):
            self.notify(f"board '{key}' is in your collection already", severity="warning")
            return
        self._add_board(key)

    def _add_board(self, port, values=None, said=()):
        """The dialog that adds the unknown board on port; values, said: after Read id (AddBoardScreen)."""
        try:
            data = actions.board.details(self.ctx, port)
            types = [t for t in actions.board.type_rows(self.ctx) if t["name"] in data["types"]]
        except FamiliarError as e:
            self._tell("board details", e)
            return
        if not types:
            self.notify(f"no board type for USB {data['usb']} ({port}): write one in {tilde(boards.types_path())}, or "
                        "in [[types]] of the project", severity="warning", timeout=10)
            return

        def answered(found):
            if found is None:  # Esc, Cancel
                return
            what, fields = found
            if what == "read":
                self._read_id(port, fields)
            elif fields["role"] == NEW_ROLE:
                self._new_role(lambda new, meaning: add(fields, new, meaning))
            else:
                add(fields, fields["role"])

        def add(fields, role, meaning=None):
            def action(ctx):
                if role:
                    boards.check_name(role, "role")  # before it is added: a wrong role adds nothing
                if meaning is not None:  # a new role: defined first, so a wrong one adds nothing
                    actions.board.add_role(ctx, role, meaning)
                data = actions.board.add(ctx, fields["name"], port, fields["type"], fields["id"] or None)
                if role:
                    actions.board.set_role(ctx, fields["name"], role)
                return data

            def done(data):
                self.notify(f"board '{data['name']}' added ({data['type']})" + (f", role {role}" if role else ""))
                self.refresh_boards()

            self.work("board add", action, done)

        self.push_screen(AddBoardScreen(port, self._roles(), types, data["has_id"], values, said), answered)

    def _read_id(self, port, fields):
        """familiar board identify: the core asks first; its output in a tile, then in the dialog again, with fields."""
        with self.port_lock:
            user = self.taken.get(port)
        if user is not None:
            self.notify(f"port {port} is in use here by {user.name}: stop it first", severity="warning")
            return

        def done(result):
            out, state = result
            self.mark_output(out.output, state)
            if state == "ok":
                said = [line for line in out.output.lines() if line.strip() and not line.startswith("familiar:")]
                self._add_board(port, fields, said)

        self.work(f"identify {port}", lambda ctx: self._run_output(
            ctx, f"identify {port}", f"identify {port}",
            lambda: actions.board.identify(ctx, port, fields["type"])[0]), done, here="identify")

    # --- the boards: their linked devices and their ports -------------------------------------------------------------

    def _link_device(self, port):
        names = list(boards.load())
        if not names:
            self.notify("no board in your collection to link it with: add one first (a)", severity="warning")
            return

        def done(data):
            monitor = ("" if data["monitor"] else "; choose the port for its monitor: Ports")
            self.notify(f"'{data['link']}' is linked with board '{data['name']}' (port {', '.join(data['ports'])})"
                        f"{monitor}", timeout=10)
            self.refresh_boards()
            self.query_one(BoardsPanel).choose(data["name"])
            self.show_board(data["name"])

        def answered(found):
            if found is not None:
                self.work("board link", lambda ctx: actions.board.link(ctx, found[0], port, found[1]), done)

        self.push_screen(LinkScreen(port, names), answered)

    def _board_ports(self, data):
        """Ports in the details of a board: its ports and its linked devices; one of them is changed."""
        name, parts = data["board"], part_options(data)

        def chosen(index):
            if index is None:
                return
            _, port, link = parts[index]
            if port is None:
                self._unlink_device(name, link)
            else:
                self.push_screen(PortScreen(name, port), lambda answer: self._set_port(name, port["interface"], answer))

        self.push_screen(ChooseScreen(f"ports of board {name}: choose one to change it", [text for text, *_ in parts]),
                         chosen)

    def _set_port(self, name, number, answer):
        if answer is None:
            return
        what, text = answer

        def done(data):
            about = [f"called {data['port_name']}" if data["port_name"] else "without a name"]
            about += ["the monitor opens it"] if data["monitor"] else []
            self.notify(f"port {data['port']} of board '{name}': {', '.join(about)}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board port", lambda ctx: actions.board.set_port(
            ctx, name, number, what == "monitor", text if what == "name" else None, what == "clear"), done)

    def _unlink_device(self, name, link):
        def action(ctx):
            if not ctx.ui.confirm(f"Unlink '{link}' from board '{name}'?",
                                  ["What you have set for its ports (names, the monitor) goes too."]):
                raise FamiliarError("nothing was done")
            return actions.board.unlink(ctx, name, link)

        def done(data):
            self.notify(f"'{link}' is no longer linked with board '{name}'")
            self.refresh_boards()
            self.show_board(name)

        self.work("board unlink", action, done)

    def _new_role(self, then):
        """The dialog of a new role; then(name, what it means) after Save (the caller defines it, in its worker)."""
        def answered(found):
            if found is not None:  # Esc, Cancel: nothing
                then(*found)

        self.push_screen(RoleDefScreen(f"a new role in profile {self.ctx.profile}"), answered)

    def action_remove_board(self):
        key = self.query_one(BoardsPanel).board()
        if key is None or is_port(key):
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
            panel = self.query_one(BoardsPanel)
            panel.renamed(old, new)
            self.refresh_boards()
            panel.choose(new)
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
            self._tell("role list", e)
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

    # --- the project, the library, a new configuration, a new pipeline -----------------------------------------------

    def action_project(self):
        """familiar project: the card of the project, a tab for each part of it."""
        def opened(name):
            self.push_screen(InfoScreen(f"device {name}", device_sections(actions.project.device(self.ctx, name))))

        try:
            data = actions.project.show(self.ctx)
        except FamiliarError as e:
            self._tell("project", e)
            return
        notes = None
        if data["notes"]:
            try:
                notes = "\n".join(actions.project.text_lines(actions.project.notes(self.ctx)))
            except FamiliarError:  # the card has the warning
                pass
        self.push_screen(ProjectScreen(f"project {data['name']}",
                                       project_sections(data, self._role_rows(data["roles"]), notes), opened))

    def action_library(self):
        """familiar library: the boards and the modules of every project, a tab each."""
        def opened(kind, row):
            if kind == "boards":
                self.push_screen(InfoScreen(f"board {row['name']}", library.board_sections(row)))
            else:
                self.push_screen(InfoScreen(f"module {row['name']}", library.module_sections(row)))

        try:
            data = actions.library.show(self.ctx)
        except FamiliarError as e:
            self._tell("library", e)
            return
        self.push_screen(library.LibraryScreen(data, opened))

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
                self._tell("config init", e)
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

    def action_command_create(self, kind="build"):
        """familiar command create: the command pasted in a window, then what would be written, then a yes."""
        try:
            proj = actions.config.need_project(self.ctx)
        except FamiliarError as e:
            self._tell("command create", e)
            return

        def save(fields, written):
            def create(yes):
                if not yes:
                    return
                try:
                    data = actions.command.create(self.ctx, **fields)
                except FamiliarError as e:
                    self._failed("command create", e)
                    screen.error(str(e))
                    return
                written()
                self.notify(f"command '{data['name']}' added to {tilde(data['file'])}")
                self._reload_project()
                self.action_show_panel("commands")
                self.query_one("#commands", Panel).choose(data["name"])

            try:
                fields["run"] = actions.command.read(fields.pop("text"))
                data = actions.command.create(self.ctx, **fields, dry_run=True)
            except FamiliarError as e:
                screen.error(str(e))
                return
            first, *entry = actions.command.create_lines(data)
            self.push_screen(ConfirmScreen(f"Write it to {Path(data['file']).name}?",
                                           [*(f"warning: {text}" for text in data["warnings"]), tilde(first), *entry]),
                             create)

        screen = CommandScreen(proj.workdir, save, kind)
        self.push_screen(screen)

    def action_pipeline_create(self):
        """familiar pipeline create: the steps chosen in a window, then what would be written, then a yes."""
        try:
            choices = actions.pipeline.choices(self.ctx)
        except FamiliarError as e:
            self._tell("pipeline create", e)
            return

        def save(name, about, steps, written):
            def create(yes):
                if not yes:
                    return
                try:
                    data = actions.pipeline.create(self.ctx, name, steps, about, yes=True)
                except FamiliarError as e:
                    self._failed("pipeline create", e)
                    screen.error(str(e))
                    return
                written()
                self.notify(f"pipeline '{name}' added to {tilde(data['file'])}")
                self._reload_project()
                self.action_show_panel("pipelines")
                self.query_one("#pipelines", Panel).choose(name)

            try:
                data = actions.pipeline.create(self.ctx, name, steps, about, dry_run=True)
            except FamiliarError as e:
                screen.error(str(e))
                return
            question = f"Write it to {Path(data['file']).name}?"
            if data["new_file"]:
                question = f"Make {Path(data['file']).name} with it, and name the file in {self.ctx.project.path.name}?"
            self.push_screen(ConfirmScreen(question, map(tilde, actions.pipeline.create_lines(data))), create)

        screen = PipelineScreen(choices, save)
        self.push_screen(screen)

    # --- the roles of the profile, the note of a board ---------------------------------------------------------------

    def action_role_add(self):
        def add(name, meaning):
            self.work("role add", lambda ctx: actions.board.add_role(ctx, name, meaning),
                      lambda data: self.notify(f"role '{data['name']}' added in profile {self.ctx.profile}"))

        self._new_role(add)

    def _own_role(self, question, then):
        """Choose a role defined in this profile (those of the project change in its file), then then(name)."""
        try:
            own = list(profiles.defined_roles(self.ctx.profile))
        except FamiliarError as e:
            self._tell("roles of the profile", e)
            return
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

    # --- the top bar, the menu ---------------------------------------------------------------------------------------

    def on_button_pressed(self, event):
        """The buttons of the top bar (those of a dialog come here too, and do nothing)."""
        if event.button.id == "bar-menu":
            self.action_menu()
        elif event.button.id == "bar-profile":
            self.action_switch_profile()
        elif event.button.id == "bar-project":
            self.action_project()
        elif (event.button.id or "").startswith("bar-tab-"):
            self.call_later(self.action_tab, int(event.button.id.removeprefix("bar-tab-")))

    def action_menu(self):
        def chosen(action):
            if action:
                self.call_later(self.run_action, action)

        self.push_screen(MenuScreen(), chosen)

    # --- the actions in their worker threads -------------------------------------------------------------------------

    def work(self, name, action, done, here=None, yields=False):
        """Run action(ctx) in a worker thread, with its own TuiUi (name; here and yields: see TuiUi); done(result)
        on the app thread. Several actions at once, but not the same one twice."""
        if any(ui.name == name for ui in self.running):
            self.notify(f"{name} is running: wait until it ends", severity="warning")
            return
        ui = TuiUi(self, name, here, yields)
        ctx = dataclasses.replace(self.ctx, ui=ui)
        self.running.append(ui)
        self._show_state()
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
        """[(name, yields)] of the action of this TUI that uses device, if it is not ui."""
        with self.port_lock:
            other = self.taken.get(device)
        return [] if other is None or other is ui else [(other.name, other.yields)]

    def take_port(self, device, ui, yielding):
        """device is used by ui from now on. The monitor that uses it gives it up first if its name is in yielding (the
        user said yes), and goes on when ui ends. Called from the worker of ui. The names of those that gave it up."""
        asked, deadline = [], time.monotonic() + TAKE_WAIT_S
        while True:
            with self.port_lock:
                other = self.taken.get(device)
                if other is None or other is ui:
                    self.taken[device] = ui
                    break
                if other.name not in yielding:
                    raise FamiliarError(f"port {device} is in use here by {other.name}: wait until it ends")
                if time.monotonic() > deadline:
                    self.wanted.pop(device, None)
                    raise FamiliarError(f"port {device}: {other.name} did not give it up: nothing was done")
                self.wanted[device] = ui
                other.pause.set()
                if other.name not in asked:
                    asked.append(other.name)
            time.sleep(WAIT_S)
        self.from_thread(self.refresh_boards)
        return asked

    def release_port(self, device, ui):
        """device is not used by ui any more, before its end: it goes straight to the action that wants it (its TuiUi
        is returned), so nothing takes it in between, or it is free (None)."""
        with self.port_lock:
            if self.taken.get(device) is not ui:
                return None
            del self.taken[device]
            other = self.wanted.pop(device, None)
            if other is not None:
                self.taken[device] = other
            return other

    def _release(self, ui):
        """The action of ui has ended: its ports are free, and who waits for its end goes on."""
        with self.port_lock:
            for device in [d for d, user in self.taken.items() if user is ui]:
                del self.taken[device]
                self.wanted.pop(device, None)
        ui.ended.set()

    # --- the profile, the paths, the configuration -------------------------------------------------------------------

    def action_about(self):
        self.push_screen(InfoScreen("familiar", (
            "A local, configurable interface over the tools of your lab.", "",
            Row("version", __version__),
            Row("license", "Apache-2.0"),
            Row("source", "https://github.com/lispio/ImpFamiliar"),
        )))

    def action_profile(self):
        ctx = self.ctx
        try:
            data = actions.profile.show(ctx)
        except FamiliarError as e:
            self._tell("profile", e)
            return
        self.push_screen(InfoScreen(f"profile {data['name']}", (
            Section("PROFILE", (Row("chosen by", ctx.chosen_by), Row("file", data["file"]),
                                Row("log", log.path_of(ctx.profile)))),
            Section("PROJECT", (Row("folder", data["project"]),
                                Row("configuration", ctx.project_path or "none found"))),
            Section("PATHS OF THE PROFILE", tuple(Row(name, folder) for name, folder in data["paths"].items())
                    or ("none: those of the project are used",)),
        )))

    def action_paths(self, chosen=None):
        """Every folder familiar works with and where it is set; Enter changes one (chosen: the one highlighted)."""
        folders = path_rows(actions.config.check(self.ctx), self.ctx.profile_data.get("paths", {}), self.ctx.user)

        def answered(index):
            if index is not None:
                self._change_path(folders[index] if index < len(folders) else None)

        self.push_screen(PathsScreen(self.ctx.profile, folders, chosen), answered)

    def _change_path(self, folder, typed=None):
        """Ask for another folder (folder None: for a new one) and use it at once, then the list again; after an error
        the dialog comes back with what was typed."""
        if folder and folder.shared and self.running:  # they work with the folder they started with
            self.notify(f"{self.busy} is running: change the path {folder.name} when it ends", severity="warning")
            self.action_paths(folder.name)
            return

        def answered(found):
            if found is None or (folder and found[1] == tilde(folder.value)):  # Esc, Cancel, or nothing changed
                self.action_paths(folder and folder.name)
                return
            name, path = found
            try:
                if folder and folder.shared:
                    data = actions.config.set_path(self.ctx, name, path or None, clear=not path)
                    text = "\n".join(actions.config.path_lines(data))
                    if not self._read_again("use the new folder"):
                        return
                else:
                    data = actions.profile.set_path(self.ctx, name, path or None, clear=not path)
                    text = f"profile {data['profile']}: " + (f"{name} = {data['path']}" if path else f"no path {name}")
                    self._reload_project()
            except FamiliarError as e:
                self._tell("path", e)
                self._change_path(folder, found)
                return
            self.notify(tilde(text), timeout=10)
            self.action_paths(name)

        self.push_screen(PathScreen(self.ctx.profile, folder, typed), answered)

    def _reload_project(self):
        """The project configuration again, with the [paths] of the profile as they are now (the --config and the
        --path of the start stay)."""
        ctx = self.ctx
        try:
            data = profiles.load(ctx.profile)
            proj = (project.load(ctx.project_path, data.get("paths"), ctx.flag_paths, ctx.cwd) if ctx.project_path
                    else None)
        except FamiliarError as e:
            self._tell("project reload", e)
            return
        self.ctx = dataclasses.replace(ctx, profile_data=data, project=proj)
        self.refresh_panels()

    def action_switch_profile(self):
        """Another profile for this TUI only (a profile is never switched for other runs): its project, its roles,
        its log. Not while an action runs: it works with the profile it started with."""
        if self.running:
            self.notify(f"{self.busy} is running: switch the profile when it ends", severity="warning")
            return
        names = profiles.names()  # only the names: a damaged file of one profile does not keep from the others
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
                self._tell("profile create", e)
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
        """The TUI works with the Context new from now on: the panels, the top bar."""
        old = self.ctx
        # the log of the start is closed by the command line; a profile opened again has the same log already
        if old.log is not self.started_log and old.log is not new.log:
            log.close(old.log)
        self.ctx, self.boards_error = new, None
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
            if data["project_config"]:
                trusted = data["project_trusted"]
                files.append(Row("trusted", "yes" if trusted else "no", None if trusted else
                                 "asked before the first run; Settings, Trust the configuration"))
                if data["pipelines_config"]:
                    files.append(Row("pipelines", data["pipelines_config"]))
                    files.append(Row("trusted", "yes" if data["pipelines_trusted"] else "no"))
            folders = list((data["paths"] or {}).items()) + [(f"{name} folder", entry)
                                                             for name, entry in data["user_paths"].items()]
            sections = [Section("Files", files),
                        Section("Paths", tuple(Row(name, entry["path"], f"from {entry['from']}")
                                               for name, entry in folders))]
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

    # --- the outputs of the commands (what the builds left) ----------------------------------------------------------

    def action_outputs(self):
        """familiar output list and output remove: the outputs that exist, to tick; the core asks before it removes
        them. Not while a command runs (a build may write there now); a monitor does not matter."""
        runs = ", ".join(ui.name for ui in self.running if not ui.yields)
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

    # --- runs of a script and of a pipeline --------------------------------------------------------------------------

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
                return self._dry_output(ctx, title, planned.cwd, [planned.step])
            return self._run_output(ctx, title, planned.path.name,
                                 lambda: actions.script.run(ctx, planned, save, duration, duration_text))

        self.work(f"{'dry run ' if dry else ''}script {name}", action, self._run_ended)

    def _run_pipeline(self, dry):
        """Run the highlighted pipeline in a tab of its own: a tile with the course of it all, and one more for each
        board or lane that works at once with others (part_output). A dry run is a tile in Main, as of a command."""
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

            return self._run_output(ctx, title, title, run, title)

        self.work(f"{'dry run ' if dry else ''}{title}", action, self._run_ended, here="pipeline")

    # --- the trust, the keys -----------------------------------------------------------------------------------------

    def action_trust(self):
        def done(result):
            data, already = result
            self.notify(actions.config.trust_text(data, already))

        self.work("trust", actions.config.trust, done)

    def action_keys(self):
        self.push_screen(InfoScreen("keys", KEYS, tabs=True))

    # --- the tabs and their outputs --------------------------------------------------------------------------------

    @property
    def outputs(self):
        """Every Output, of every tab."""
        return [output for tab in self.tabs for output in tab.outputs]

    @property
    def selected(self):
        """The Output of the tile chosen in the tab shown, or None."""
        return self.tab.selected

    async def _new_output(self, ui, title, tab_name=None):
        """A new Output of the action of ui, chosen in its tab: the one made for tab_name (a new one if there is none),
        or Main; its TabOutput (ui.output too). Its tab is shown, but not over one the user went to meanwhile."""
        self.outputs_made += 1
        output = Output(self.outputs_made, title, ui)
        tab = self.tabs[0]
        if tab_name is not None:
            tab = (next((t for t in self.tabs if t.made_for == tab_name), None) or self._new_tab(tab_name, tab_name)
                   or tab)  # no number left: Main
        tab.outputs.append(output)
        tab.selected = output
        ui.output = TabOutput(self, output)
        if self.tab in (tab, self.tabs[0]):
            await self._show_tab(tab)
        self._show_tabs()
        return ui.output

    async def part_output(self, part):
        """The TabOutput of a TuiPart: in the tile its name had in an earlier step of the action, or in a new one in the
        tab where the output of the action is now. The tile chosen stays chosen."""
        action = part.parent.output.output
        output = part.parent.parts.get(part.part_name)
        if output is None or output not in self.outputs:  # the first step, or closed since
            self.outputs_made += 1
            output = part.parent.parts[part.part_name] = Output(
                self.outputs_made, f"{part.part_name} · {action.title_text}", part)
            tab = next((tab for tab in self.tabs if action in tab.outputs), self.tabs[0])
            tab.outputs.append(output)
            if tab is self.tab:
                await self._show_tab(tab)
        self.mark_output(output, "running")
        return TabOutput(self, output)

    def _new_tab(self, name, made_for=None):
        """A new tab with the first free number, or None when there is none left."""
        number = next((n for n in range(MAX_TABS) if n not in [tab.number for tab in self.tabs]), None)
        if number is None:
            return None
        tab = Tab(number, name, made_for)
        self.tabs.append(tab)
        self.tabs.sort(key=lambda tab: tab.number)
        return tab

    async def _show_tab(self, tab):
        """tab on the screen. The tiles of the others are only hidden: every action goes on, its lines too."""
        if tab is not self.tab:
            self.zoomed = False
        self.tab, tab.alert = tab, False
        if not tab.tiles.is_attached:
            await self.query_one("#outputs").mount(tab.tiles)
        await tab.tiles.fill(tab.outputs)
        self._arrange()
        self._show_tabs()

    def _arrange(self):
        """What is on the screen: the tiles of the tab shown, all or the one zoomed; over them the panels, only in
        Main without a zoom."""
        panels, hide = self.query_one("#panels"), self.zoomed or self.tab is not self.tabs[0]
        if hide and panels.display:
            self.before_hide = self.focused
        back = panels.display is False and not hide
        panels.display = not hide
        self.query_one("#outputs").display = bool(self.tab.outputs)
        for tab in self.tabs:
            tab.tiles.display = tab is self.tab
        self.tab.tiles.alone = self.selected if self.zoomed else None
        self.tab.tiles.place()
        if self.selected is not None:
            self.select_output(self.selected)
            tile = self.tab.tiles.tile(self.selected)
            if hide and tile is not None:
                tile.focus_log()  # the arrows and Page Up scroll it
        if back and self.before_hide is not None and self.before_hide.is_attached:
            self.before_hide.focus()
        self.refresh_bindings()

    def _show_tabs(self):
        if not self.is_running:  # the end of an action while the app closes: the bar may be gone
            return
        self.query_one(TopBar).show_tabs(self.tabs, self.tab)

    def mark_output(self, output, state):
        """The state of output now, on its tile and on the dot of its tab."""
        output.state = state
        tab = next((tab for tab in self.tabs if output in tab.outputs), None)
        if tab is None:  # closed meanwhile
            return
        tile = tab.tiles.tile(output)
        if tile is not None:
            tile.border_title = output.mark
        if state in FAILED and tab is not self.tab:
            tab.alert = True
        self._show_tabs()

    def select_output(self, output):
        """The tile of output is the one chosen in the tab shown: s, x, t and z work on it."""
        if output not in self.tab.outputs:  # a focus that comes late, of one closed or of another tab
            return
        self.tab.selected = output
        for tile in self.tab.tiles.query(Tile):
            tile.set_class(tile.output is output, "chosen")
            if tile.output is output:
                tile.scroll_visible()

    async def action_tab(self, number):
        tab = next((tab for tab in self.tabs if tab.number == number), None)
        if tab is not None and tab is not self.tab:
            await self._show_tab(tab)

    def check_action(self, action, parameters):
        """A key that works on a highlighted row does nothing, and is not in the footer, while the panels are hidden:
        nobody sees which board or command it would take."""
        return not ((self.zoomed or self.tab is not self.tabs[0]) and action in PANEL_ACTIONS)

    def action_zoom(self):
        """The tile chosen in the whole window, or everything as before. Every action goes on, its lines too."""
        if self.selected is None:
            self.notify("no output to zoom", severity="warning")
            return
        self.zoomed = not self.zoomed
        self._arrange()

    # --- runs of a command, the monitor, what the keys do with a tile and a tab --------------------------------------

    def _highlighted(self):
        """(command, variant, board, port) as highlighted; the board only for a command that works on one."""
        command = self.query_one("#commands", Panel).current()
        if command is None:
            return None
        variant = self.query_one("#variants", Panel).current()
        board = port = None
        if self.ctx.project.commands[command].board:
            key = self.query_one(BoardsPanel).board()
            board, port = (None, key) if is_port(key) else (key, None)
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
                return self._dry_output(ctx, title, data["workdir"] + where, data["steps"])
            return self._run_output(ctx, title, planned.label,
                                 lambda: actions.run.run(ctx, planned, save, duration, duration_text))

        self.work(name, action, self._run_ended, here=command)

    def _dry_output(self, ctx, title, where, steps):
        """What would run, in a new tile; (its TabOutput, state). From the worker of the action."""
        out = self.from_thread(self._new_output, ctx.ui, f"dry run: {title}")
        for line in [f"in {where}:"] + [f"  {project.show(step)}" for step in steps]:
            out.line(line)
        return out, "ok"

    def _run_output(self, ctx, title, label, run, tab_name=None):
        """run() (it gives a runner.Result) with its output in a new tile (tab_name: see _new_output); (its TabOutput,
        state). From the worker."""
        out = self.from_thread(self._new_output, ctx.ui, title, tab_name)
        try:
            result = run()
        except FamiliarError as e:
            out.note(f"familiar: {e}")
            self.from_thread(self.mark_output, out.output, "error")
            raise
        if result.status == "ok":
            out.note(f"familiar: {label}: done")
        return out, result.status

    def _run_ended(self, result):
        out, state = result
        self.mark_output(out.output, state)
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
        """R: the options of a run in a dialog (with those of the last time of the command or the script), then Run or
        Dry run."""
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

    def _monitored(self):
        """(board, port, what it is called) of the highlighted row: a board, with the port set for its monitor (port
        None), or one port of it. None, and the user is told why, when there is nothing to monitor."""
        panel = self.query_one(BoardsPanel)
        key = panel.board()
        if key is None:
            self.notify("no board to monitor", severity="warning")
            return None
        board, port = (None, key) if is_port(key) else (key, None)
        is_part, part = panel.part()
        if not is_part:
            return board, port, key
        if part is None:
            self.notify(f"this part of {key} is not connected", severity="warning")
            return None
        return board, part["port"], f"{board} {part['interface']}" if board and part["interface"] else part["port"]

    def _monitor(self, which, reset, save=None, duration=None, duration_text=None):
        """The monitor of which (_monitored); save, duration: as --save and --duration. It always connects again
        when the board comes back ([monitor] reconnect: how long it waits), and after another action on the board."""
        if which is None:
            return
        board, port, name = which

        def action(ctx):
            out = self.from_thread(self._new_output, ctx.ui, f"monitor {name}")
            try:
                status = actions.monitor.watch(ctx, board, None, port, reset=reset, save=save, duration=duration,
                                               duration_text=duration_text, reconnect="")
            except FamiliarError as e:
                out.note(f"familiar: {e}")
                self.from_thread(self.mark_output, out.output, "error")
                raise
            finally:
                out.close()
            if status == "interrupted":
                out.note(f"familiar: monitor ended ({ctx.ui.stop_key})")
            return out, status

        def done(result):
            out, state = result
            self.mark_output(out.output, state)

        self.work(f"monitor {name}", action, done, here="monitor", yields=True)

    def action_monitor(self):
        self._monitor(self._monitored(), reset=False)

    def action_monitor_reset(self):
        self._monitor(self._monitored(), reset=True)

    def action_monitor_options(self):
        """o: the options of a monitor in a dialog (with those of the last time of the board), then the monitor."""
        which = self._monitored()
        if which is None:
            return
        name = which[2]

        def chosen(answer):
            if answer is not None:
                self.last_options["monitor", name] = answer["fields"]
                self._monitor(which, answer["reset"], answer["save"], answer["duration"], answer["duration_text"])

        self.push_screen(OptionsScreen(f"monitor {name} with options", self._save_folder(),
                                       self.last_options.get(("monitor", name)), monitor=True), chosen)

    def action_stop(self):
        output = self.selected
        if output is None or not output.active:
            self.notify("nothing runs in the tile chosen", severity="warning")
            return
        output.ui.stop.set()
        self.notify(f"stopping {output.ui.name}")

    async def action_close_output(self):
        output = self.selected
        if output is None:
            return
        if output.active:
            self.notify(f"{output.ui.name} is running: stop it first ({output.ui.stop_key})", severity="warning")
            return
        await self._take_out(self.tab, [output])

    async def action_close_ended(self):
        """Close every output of the tab shown that does not run."""
        await self._take_out(self.tab, [output for output in self.tab.outputs if not output.active])

    async def _take_out(self, tab, outputs, then=None):
        """Take outputs out of tab; without outputs left it goes too (Main stays), and then, or Main, is shown."""
        if not outputs:
            return
        shown = tab is self.tab
        if shown:
            self.zoomed = False
        tab.outputs = [output for output in tab.outputs if output not in outputs]
        if tab.selected in outputs:
            tab.selected = tab.outputs[-1] if tab.outputs else None
        if tab.outputs or tab is self.tabs[0]:
            for tile in [tile for tile in tab.tiles.query(Tile) if tile.output in outputs]:
                await tile.remove()
            then = tab
        else:
            self.tabs.remove(tab)
            await tab.tiles.remove()
        await self._show_tab(then or self.tabs[0] if shown else self.tab)

    def action_move_output(self):
        """The tile chosen to another tab, or to a new one; its action goes on, and the user stays in this tab."""
        output, source = self.selected, self.tab
        if output is None:
            self.notify("no output to move", severity="warning")
            return
        others = [tab for tab in self.tabs if tab is not source]

        async def move(target):
            target.outputs.append(output)
            target.selected = output
            await self._take_out(source, [output], target)
            self.notify(f"{output.title_text}: in the tab {target.title}")

        async def named(name):
            if name is not None:
                await move(self._new_tab(name))

        def ask_name():
            self.push_screen(TabNameScreen("a new tab: its name (empty: only its number)",
                                           [tab.name for tab in self.tabs]), named)

        async def chosen(index):
            if index is None:
                return
            if index < len(others):
                await move(others[index])
            else:
                ask_name()

        if others:
            new = ["+ new tab"] if len(self.tabs) < MAX_TABS else []
            self.push_screen(ChooseScreen(f"Move {output.title_text} to the tab:",
                                          [tab.title for tab in others] + new), chosen)
        else:
            ask_name()

    def action_rename_tab(self):
        tab = self.tab
        if tab is self.tabs[0]:
            self.notify("Main keeps its name: show the tab to rename first", severity="warning")
            return

        def answered(name):
            if name is not None:
                tab.name = name
                self._show_tabs()

        self.push_screen(TabNameScreen(f"a new name for the tab {tab.title}",
                                       [t.name for t in self.tabs if t is not tab], tab.name), answered)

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
