# SPDX-License-Identifier: Apache-2.0
"""FamiliarApp: the window of the TUI (the top bar, the panels, the tabs), its keys and its layout; made of the classes
of the other modules of familiar.tui.app (Details, Boards, Builds, Project, Tabs, Runs), one part of it each."""

import dataclasses
import threading
import time
from pathlib import Path

from textual import constants
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import Footer, Static

from ... import actions
from ...common.errors import FamiliarError
from ..dialogs.builds import PANEL_COLUMNS, PANEL_TABS, BuildsPanel
from ..dialogs.paths import NEW_PATH
from ..info import InfoScreen
from ..keys import KEYS
from ..menu import MenuScreen, TopBar
from ..panels import BoardsPanel, EntriesPanel, Panel, command_rows, script_path, script_rows, variant_rows
from ..pipeline import pipeline_rows, step_rows
from ..tabs import MAX_TABS, Tab
from ..ui import TuiUi
from .boards import Boards
from .builds import Builds
from .details import Details
from .project import Project
from .runs import Runs
from .tabs import Tabs

# the actions on the highlighted rows of the panels: not while the panels are hidden (a zoom, another tab)
PANEL_ACTIONS = ("run", "run_options", "dry_run", "monitor", "monitor_reset", "monitor_options", "add_board",
                 "remove_board", "next_panel", "board_history", "next_builds", "mark_build", "copy_builds",
                 "remove_builds", "tag_build", "flash_build")
SIDES = ("commands", "scripts", "pipelines")  # what the right side shows, one of them (c: the next one)

TAKE_WAIT_S = 5  # how long an action waits for a monitor to give its port up
WAIT_S = 0.05


class FamiliarApp(Details, Boards, Builds, Project, Tabs, Runs, App):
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
    /* Close in the Bar on top (familiar.tui.info): one line, also in a window, after the frame of ModalScreen */
    Bar Button { height: 1; min-width: 0; border: none; padding: 0 1; }
    Bar Button:hover, Bar Button:focus { border: none; background: $accent; }
    #panels { height: 1fr; }
    #left, #right { width: 1fr; }
    #builds-single, #builds-pipelines { display: none; }
    #left.single #builds-all, #left.pipelines #builds-all { display: none; }
    #left.single #builds-single, #left.pipelines #builds-pipelines { display: block; }
    #right.scripts #commands, #right.scripts #variants, #scripts { display: none; }
    #right.scripts #scripts { display: block; }
    #right #about { display: none; height: auto; max-height: 50%; border: round $primary; padding: 0 1; }
    #right #about:focus { border: round $accent; }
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
                Binding("b", "builds", "Builds", show=False),
                Binding("B", "next_builds", "The next tab of Builds", show=False),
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
        self.pipelines = {}  # name -> the row of each pipeline in the panel (actions.act_pipeline.listing.list_all)
        self.command_list = ([], "")  # (the rows of actions.act_run.commands, the note of the panel): read, then shown
        self.scripts = {}  # file -> the row of each script in the panel (actions.act_script.rows_of)
        self.builds_side = PANEL_TABS[0]  # what the panel Builds shows (B)
        self.outputs_in_tabs = ctx.outputs == "tabs"  # a new output in a tab for each command ([tui] outputs)
        self.views_in_tab = ctx.views_in_tab  # the views that open in a tab of their own ([tui] views_in_tab)
        self.started_theme = None  # the colour theme it started with ([tui] theme); None: not started yet
        self.kept_builds, self.builds_error = [], None  # the builds of current (actions.act_archive.list_all)
        self.marked_builds = set()  # the folders of the builds marked in the panel Builds (Space)
        self.board_builds = {}  # board -> the IDs of its builds (actions.act_history.builds_of), while the same
        self.last_options = {}  # ("run", command), ("monitor", board) or ("script", file) -> the fields of
                                # its options the last time, in this TUI only, never saved

    @property
    def busy(self):
        """The names of the actions that run now, or None."""
        return ", ".join(ui.name for ui in self.running) or None

    def compose(self) -> ComposeResult:
        yield TopBar()
        with Horizontal(id="panels"):
            with Vertical(id="left"):
                yield BoardsPanel(id="boards")
                for tab in PANEL_TABS:
                    yield BuildsPanel("Builds", PANEL_COLUMNS[tab], id=f"builds-{tab}")
            with Vertical(id="right"):
                yield EntriesPanel("Commands", ("Command", "Help"), id="commands")
                yield Panel("Variants", ("Variant", "State", "Help"), id="variants")
                yield Panel("Scripts", ("Script", "Help"), id="scripts")
                with VerticalScroll(id="about"):
                    yield Static(markup=False)
                yield EntriesPanel("Pipelines", ("Pipeline", "Last run", "Help"), id="pipelines")
                yield Panel("Steps", ("", "Step"), id="steps")
        with Vertical(id="outputs"):
            yield self.tab.tiles
        yield Footer()

    def on_mount(self):
        self._start_theme()
        self._title_panels()
        self._show_tabs()
        self.refresh_panels()
        self.query_one("#commands", Panel).query_one("DataTable").focus()  # not the top bar: the arrows work at once
        self.set_interval(self.ctx.boards_refresh, self.refresh_boards)  # connected, busy, not connected

    def _start_theme(self):
        """The colour theme of [tui] theme, when it is one of Textual: the palette (ctrl+p) and its themes are of
        Textual, familiar only keeps the name of the one chosen (keep_theme)."""
        wanted = self.ctx.theme
        if wanted and wanted in self.available_themes:
            self.theme = wanted
        elif wanted:
            self.notify(f"[tui] theme '{wanted}' is not a theme of this Textual: the default one", severity="warning",
                        timeout=10)
        self.started_theme = self.theme

    def keep_theme(self):
        """After the TUI closes: the colour theme chosen (ctrl+p, Change theme) goes to [tui] theme of the user
        configuration, when it is not the one it started with; the default one takes the key away. Why it could not
        be kept, or None."""
        if self.started_theme is None or self.theme == self.started_theme:
            return None
        try:
            actions.act_config.set_theme(self.ctx, self.theme, constants.DEFAULT_THEME)
        except (FamiliarError, OSError) as e:
            self._failed("theme", e)
            return str(e)
        return None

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
        self.query_one(TopBar).show(self.ctx.profile, actions.act_history.project_name(self.ctx), self.connected,
                                    len(self.running))

    # --- the panels --------------------------------------------------------------------------------------------------

    def refresh_boards(self):
        """Read the boards again: which are connected, which busy. Called by a timer and by the end of an action, so
        also while the app closes: its widgets go one by one then (a table before its panel), nothing to refresh."""
        if not self.is_running:
            return
        panel = self.query_one(BoardsPanel)
        try:
            rows = actions.act_board.list_all(self.ctx, all_=True)
        except FamiliarError as e:
            if str(e) != self.boards_error:
                self._failed("boards", e)
            self.boards_error, self.connected = str(e), None
            self._show_state()
            panel.show_boards([], str(e))
            self.show_commands()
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
        self.fill_builds()  # the role of the highlighted board may have changed
        self.show_commands()  # and its tools

    def refresh_panels(self):
        """Read the boards and the commands again; the highlighted rows stay where they were."""
        if not self.is_running:  # the app closes
            return
        self.read_builds()
        try:
            rows = actions.act_run.commands(self.ctx)
        except FamiliarError as e:
            self._failed("commands", e)
            self.command_list = ([], str(e))
        else:
            self.command_list = (rows, "" if rows else "no commands")
        self.refresh_boards()  # it shows the commands too, for the highlighted board
        self.show_variants(self.query_one("#commands", Panel).current())
        self.show_scripts()
        self.show_pipelines()

    def board_tools(self):
        """(name, tools) of the highlighted board of the collection; None when it is not one, or has no tools: then
        every command fits it."""
        panel = self.query_one(BoardsPanel)
        key = panel.board()
        row = next((r for r in panel.read if r["board"] is not None and r["board"] == key), None)
        return (row["board"], tuple(row["tools"])) if row is not None and row["tools"] else None

    def command_unfit(self, name, variant=None):
        """Why the command name does not fit the highlighted board (or the build of variant), "" when it does."""
        board, tools = self.board_tools() or (None, ())
        if board is None and variant is None:
            return ""
        try:
            return actions.act_run.unfit(self.ctx, name, board, tools, variant)
        except FamiliarError:  # no project, no such command: nothing to say
            return ""

    def show_commands(self):
        """The commands as read last, those that do not fit the highlighted board greyed, with why; the title says
        which board, when it has tools."""
        if not self.is_running:
            return
        rows, note = self.command_list
        self.query_one("#commands", Panel).show(command_rows(rows, self.command_unfit), note)
        self._title_panels()

    def _title_panels(self):
        """Commands | Scripts | Pipelines as the title of each, the one shown marked; a click on a word shows it. The
        commands are for the highlighted board, when it has tools: " · for nordic-1 (jlink)"."""
        found = self.board_tools()
        board = f" · for {found[0]} ({', '.join(found[1])})" if found else ""  # names: no [ ] in them
        for name in SIDES:
            words = [f"[{'bold reverse ' if which == name else ''}@click=app.show_panel('{which}')]{which.title()}[/]"
                     for which in SIDES]
            self.query_one(f"#{name}", Panel).border_title = " | ".join(words) + (board if name == "commands" else "")

    def show_scripts(self):
        """The scripts of every folder, under its name, and the ones used last."""
        panel = self.query_one("#scripts", Panel)
        try:
            folders = [(f.title, actions.act_script.rows_of(f) if f.where.is_dir() else None)
                       for f in actions.act_script.folders(self.ctx)]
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
        panel.show(script_rows(folders, actions.act_script.recent(self.ctx)), "" if self.scripts else "no scripts")
        self.show_about()

    def show_about(self):
        """Under the scripts: the whole description the highlighted one has at its start, only when it has one."""
        row = self.scripts.get(script_path(self.query_one("#scripts", Panel).current()))
        text = actions.act_script.about(Path(row["path"])) if row else ""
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
            rows = actions.act_pipeline.listing.list_all(self.ctx)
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
            command, kind, rows = actions.act_run.variants(self.ctx, name)
        except FamiliarError as e:
            self._failed("variants", e)
            panel.show([], str(e))
            return
        panel.show(*variant_rows(command, kind, rows))

    def on_data_table_row_highlighted(self, event):
        panel = event.data_table.parent
        if panel is None or not self.is_running:  # the app closes: its widgets go one by one
            return
        if panel.id == "boards":
            self.fill_builds()
            self.show_commands()  # greyed for this board
        elif panel.id == "commands":  # a heading never comes here: the panel stops it
            self.show_variants(panel.current())
        elif panel.id == "scripts":
            self.show_about()
        elif panel.id == "pipelines":
            self.show_steps()

    def action_refresh(self):
        self.refresh_panels()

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

    # --- the trust, the keys -----------------------------------------------------------------------------------------

    def action_trust(self):
        def done(result):
            data, already = result
            self.notify(actions.act_config.trust_text(data, already))

        self.work("trust", actions.act_config.trust, done)

    def action_keys(self):
        self.push_screen(InfoScreen("keys", KEYS, tabs=True))

    def check_action(self, action, parameters):
        """A key that works on a highlighted row does nothing, and is not in the footer, while the panels are hidden:
        nobody sees which board or command it would take."""
        return not ((self.zoomed or self.tab is not self.tabs[0]) and action in PANEL_ACTIONS)
