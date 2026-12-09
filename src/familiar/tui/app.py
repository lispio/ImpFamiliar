# SPDX-License-Identifier: Apache-2.0
"""The TUI application: the menu bar and its menus, the panels (boards, commands, variants), the tabs with the
output of the runs, the dialogs that show information, and the actions it runs.

Everything works with the mouse and with the keyboard: a click, or Tab and Enter; Esc closes a menu or a dialog.
An action runs in a worker thread, one at a time: its questions come as dialogs (TuiUi), its errors as notifications.
A run works on what is highlighted: the command, its variant, and the board (for a command with board = true).
"""

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, OptionList, Static, TabbedContent
from textual.widgets.option_list import Option

from .. import __version__, actions, boards, log, project
from ..errors import FamiliarError
from .board import AddBoardScreen, BoardScreen, NoteScreen, RoleScreen, board_lines, presents_itself
from .output import OutputPane, TabOutput
from .panels import Panel, board_rows, variant_rows
from .ui import ConfirmScreen, TuiUi

# (key, title, items): an item is (action, label); the action is a method action_<name> of the app.
MENUS = (
    ("familiar", "Familiar", (("about", "About familiar"), ("quit", "Quit"))),
    ("profile", "Profile", (("profile", "Show the profile"), ("trust", "Trust the configuration"))),
    ("view", "View", (("refresh", "Refresh  F5"),)),
    ("help", "Help", (("keys", "Keys"),)),
)

KEYS = (
    "q            quit",
    "F1           this list",
    "F5           refresh the boards, the commands and the variants",
    "             (the boards also by themselves: [tui] boards_refresh, 2s if not set)",
    "Up, Down     the row before, the next row in a panel",
    "r            run the highlighted command: its highlighted variant, on the highlighted board",
    "d            dry run: what would run, in a new tab; nothing runs",
    "s            stop the run",
    "m            the monitor of the highlighted board, in a new tab (it never restarts the board)",
    "M            the monitor with a restart of the board first (asks; Shift+m)",
    "a            add the highlighted unknown board to your collection, with a role",
    "Delete       remove the highlighted board from your collection (asks first)",
    "x            close the tab shown (not while it runs)",
    "Tab          the next item (Shift+Tab: the one before)",
    "Enter        open a menu, choose an item; on a board: its details and its note",
    "             (a double click on a board too)",
    "Esc          close a menu or a dialog",
    "Mouse        click the menu bar, the items and the keys at the bottom",
)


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


class InfoScreen(ModalScreen):
    """A dialog with a title and lines of text, closed with Close, Esc or Enter."""

    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = """
    InfoScreen { align: center middle; }
    InfoScreen > Vertical { width: 72; max-width: 90%; height: auto; border: round $accent; padding: 1 2;
                            background: $surface; }
    InfoScreen .title { text-style: bold; margin-bottom: 1; }
    InfoScreen Button { margin-top: 1; }
    """

    def __init__(self, title, lines):
        super().__init__()
        self.title_text, self.lines = title, list(lines)

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Static("\n".join(self.lines), markup=False)  # paths may hold [ ]: no markup
            yield Button("Close")

    def on_mount(self):
        self.query_one(Button).focus()

    def on_button_pressed(self, event):
        self.dismiss(None)


class FamiliarApp(App):
    """The TUI of one run: ctx is its Context, as for a command of the command line."""

    TITLE = "familiar"
    CSS = """
    #menubar { dock: top; height: 1; background: $panel; }
    #menubar Button { height: 1; min-width: 0; border: none; padding: 0 1; background: $panel; }
    #menubar Button:hover, #menubar Button:focus { background: $accent; }
    #menubar .spacer { width: 1fr; }
    #where { width: auto; padding: 0 1; color: $text-muted; }
    #panels { height: 1fr; }
    #boards, #right { width: 1fr; }
    #outputs { height: 1fr; display: none; }
    """
    BINDINGS = [("q", "quit", "Quit"), ("f1", "keys", "Keys"), ("f5", "refresh", "Refresh"), ("r", "run", "Run"),
                ("d", "dry_run", "Dry run"), ("m", "monitor", "Monitor"), ("M", "monitor_reset", "Monitor+reset"),
                ("a", "add_board", "Add board"), Binding("delete", "remove_board", "Remove board", show=False),
                ("s", "stop", "Stop"), ("x", "close_tab", "Close tab")]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.ui = TuiUi(self)
        self.busy = None  # the name of the action that runs now
        self.boards_error = None  # the last error of the Boards panel: it goes to the log once, not every time
        self.tabs_made = 0
        self.monitor_port = None  # the port of the monitor of this TUI: ports.holders never names this process
        self.ports = {}  # the port of each row of the Boards panel (None: not connected)

    def compose(self) -> ComposeResult:
        with Horizontal(id="menubar"):
            for key, title, _ in MENUS:
                yield Button(title, id=f"menu-{key}")
            yield Static(classes="spacer")
            yield Static(f"profile {self.ctx.profile}", id="where", markup=False)
        with Horizontal(id="panels"):
            yield Panel("Boards", ("Board", "Type", "Role", "State", "Port", "Note"), id="boards")
            with Vertical(id="right"):
                yield Panel("Commands", ("Command", "Help"), id="commands")
                yield Panel("Variants", ("Variant", "State", "Help"), id="variants")
        yield TabbedContent(id="outputs")
        yield Footer()

    def on_mount(self):
        self.refresh_panels()
        self.set_interval(self.ctx.boards_refresh, self.refresh_boards)  # connected, busy, not connected

    def _failed(self, name, error):
        """As in the command line: the kind of the error in the log, its text (paths) only with --debug."""
        self.ctx.log.error("tui: %s failed (%s)", name, type(error).__name__)
        self.ctx.log.debug("error: %s", error)

    def refresh_boards(self):
        """Read the boards again: which are connected, which busy."""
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
        for row in rows:
            if self.monitor_port and row["port"] == self.monitor_port:
                row["in_use"] = row["in_use"] + ["monitor here"]
        self.ports = {r["board"] or r["port"]: r["port"] for r in rows}
        panel.show(board_rows(rows), "" if any(r["port"] for r in rows) else "no USB serial port connected")

    def refresh_panels(self):
        """Read the boards and the commands again; the highlighted rows stay where they were."""
        self.refresh_boards()
        panel = self.query_one("#commands", Panel)
        try:
            rows = actions.run.commands(self.ctx)
        except FamiliarError as e:
            self._failed("commands", e)
            panel.show([], str(e))
        else:
            panel.show([(r["name"], (r["name"], r["help"] or "")) for r in rows], "" if rows else "no commands")
        self.show_variants(panel.current())

    def show_variants(self, name):
        """The variants of the command name (None: no command), with what is built or ready."""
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
        if event.data_table.parent.id == "commands":
            self.show_variants(event.row_key.value)

    def action_refresh(self):
        self.refresh_panels()

    # --- the details of a board, its note --------------------------------------------------------------------------

    def on_panel_opened(self, event):
        if event.panel.id == "boards":
            self.show_board(event.key)

    def show_board(self, key):
        """The details of the board key (a name, or the port of an unknown board): Set role and Edit note for a
        board of the collection, Add board for an unknown one that presents itself."""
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
            elif choice == "add":
                self._add_board(data["port"])
            elif choice == "remove":
                self._remove_board(name)

        def reveal():
            try:
                shown = actions.board.details(self.ctx, key, show_id=True)
            except FamiliarError as e:
                self._failed("board id", e)
                self.notify(str(e), severity="error", timeout=10)
                return None
            return board_lines(shown, self.ctx.profile)

        title = f"board {name}" if name else f"board on {data['port']}"
        can_show = data["has_id"] and data["id"] is None
        if name:
            buttons = [("role", "Set role"), ("edit", "Edit note"), ("remove", "Remove")]
        else:
            buttons = [("add", "Add board")] if presents_itself(data) else []
        self.push_screen(BoardScreen(title, board_lines(data, self.ctx.profile), buttons,
                                     reveal if can_show else None), answered)

    def _roles(self):
        """The roles of the project, {name: what it means}; empty: any name."""
        return self.ctx.project.roles if self.ctx.project else {}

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

            def action(ctx):
                if role:
                    boards.check_name(role, "role")  # before it is added: a wrong role adds nothing
                data = actions.board.add(ctx, name, port=port)
                if role:
                    actions.board.set_role(ctx, name, role)
                return data

            def done(data):
                self.notify(f"board '{data['name']}' added ({data['type']})" + (f", role {role}" if role else ""))
                self.refresh_boards()

            self.work("board add", action, done)

        self.push_screen(AddBoardScreen(port, self._roles()), answered)

    def action_remove_board(self):
        key = self.query_one("#boards", Panel).current()
        if key is None or key.startswith("/"):
            self.notify("no board of your collection is highlighted", severity="warning")
            return
        self._remove_board(key)

    def _remove_board(self, name):
        """Remove a board from the collection: the core asks first (No has the focus)."""
        def done(data):
            self.notify(f"board '{data['name']}' removed")
            self.refresh_boards()

        self.work("board remove", lambda ctx: actions.board.remove(ctx, name), done)

    def _set_role(self, name, role):
        if role is None:  # Esc: the role stays as it was
            return

        def done(data):
            self.notify(f"board '{name}' " + (f"is {data['role']}" if data["role"] else "has no role") +
                        f" in profile {self.ctx.profile}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board role", lambda ctx: actions.board.set_role(ctx, name, role or None, clear=not role), done)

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

    def work(self, name, action, done):
        """Run action(ctx) in a worker thread; done(result) on the app thread. One action at a time."""
        if self.busy:
            self.notify(f"{self.busy} is running: wait until it ends", severity="warning")
            return
        self.busy = name
        self.ctx.log.info("tui: %s", name)

        def job():
            try:
                result = action(self.ctx)
            except FamiliarError as e:
                self._failed(name, e)
                self.from_thread(self._ended, None, (str(e), "error"))
                return
            self.from_thread(self._ended, lambda: done(result), None)

        self.run_worker(job, thread=True)  # anything but a FamiliarError is a bug: the app ends and shows it

    def from_thread(self, callback, *args):
        """call_from_thread, unless the app has closed meanwhile (then nothing is shown any more)."""
        try:
            return self.call_from_thread(callback, *args)
        except RuntimeError:
            return None

    def _ended(self, then, error):
        self.busy = None
        if error:
            self.notify(error[0], severity=error[1], timeout=10)
        if then:
            then()

    def action_about(self):
        self.push_screen(InfoScreen("familiar", (
            f"version {__version__}",
            "A local, configurable interface over the tools of your lab.",
            "Apache-2.0 · https://github.com/lispio/ImpFamiliar",
        )))

    def action_profile(self):
        ctx, data = self.ctx, actions.profile.show(self.ctx)
        self.push_screen(InfoScreen(f"profile {data['name']}", (
            f"chosen by:              {ctx.chosen_by}",
            f"profile file:           {data['file']}",
            f"project folder:         {data['project'] or '-'}",
            f"project configuration:  {ctx.project_path or 'none found'}",
            f"log:                    {log.path_of(ctx.profile)}",
        )))

    def action_trust(self):
        def done(result):
            data, already = result
            self.notify(f"{data['file']} is trusted {'already' if already else 'now'}")

        self.work("trust", actions.config.trust, done)

    def action_keys(self):
        self.push_screen(InfoScreen("keys", KEYS))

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

    async def _new_tab(self, title):
        """A new tab for the output of a run, shown at once; its TabOutput."""
        self.tabs_made += 1
        pane = OutputPane(title, id=f"tab-{self.tabs_made}")
        tabs = self.query_one("#outputs", TabbedContent)
        tabs.display = True
        await tabs.add_pane(pane)
        tabs.active = pane.id
        return TabOutput(self, pane)

    def _mark(self, pane, state):
        pane.state = state
        self.query_one("#outputs", TabbedContent).get_tab(pane.id).label = f"{pane.MARKS[state]} {pane.title_text}"

    def _start(self, dry):
        found = self._highlighted()
        if found is None:
            self.notify("no command to run", severity="warning")
            return
        command, variant, board, port = found

        def action(ctx):
            ctx.ui.stop.clear()
            planned = actions.run.plan(ctx, command, variant, board, None, port)
            title = planned.label + (f" · {planned.target.describe()}" if planned.target else "")
            if dry:
                data = actions.run.dry_run(ctx, planned)
                out = self.from_thread(self._new_tab, f"dry run: {title}")
                where = f" (board: {data['board']})" if data["board"] else ""
                for line in [f"in {data['workdir']}{where}:"] + [f"  {project.show(s)}" for s in data["steps"]]:
                    out.line(line)
                return out, "ok"
            out = self.from_thread(self._new_tab, title)
            ctx.ui.output = out
            try:
                result = actions.run.run(ctx, planned)
            except FamiliarError as e:
                out.note(f"familiar: {e}")
                self.from_thread(self._mark, out.pane, "error")
                raise
            finally:
                ctx.ui.output = None
            if result.status == "ok":
                out.note(f"familiar: {planned.label}: done")
            return out, result.status

        def done(result):
            out, state = result
            self._mark(out.pane, state)
            self.refresh_panels()  # what is built now

        self.work(f"dry run {command}" if dry else f"run {command}", action, done)

    def action_run(self):
        self._start(dry=False)

    def action_dry_run(self):
        self._start(dry=True)

    def _monitor(self, reset):
        key = self.query_one("#boards", Panel).current()
        if key is None:
            self.notify("no board to monitor", severity="warning")
            return
        board, port = (None, key) if key.startswith("/") else (key, None)
        device = self.ports.get(key)

        def action(ctx):
            ctx.ui.stop.clear()
            out = self.from_thread(self._new_tab, f"monitor {key}")
            ctx.ui.output = out
            self.from_thread(self._monitoring, device)
            try:
                status = actions.monitor.watch(ctx, board, None, port, reset=reset)
            except FamiliarError as e:
                out.note(f"familiar: {e}")
                self.from_thread(self._mark, out.pane, "error")
                raise
            finally:
                out.close()
                ctx.ui.output = None
                self.from_thread(self._monitoring, None)
            if status == "interrupted":
                out.note(f"familiar: monitor ended ({ctx.ui.stop_key})")
            return out, status

        def done(result):
            out, state = result
            self._mark(out.pane, state)

        self.work(f"monitor {key}", action, done)

    def _monitoring(self, device):
        """The port of the monitor of this TUI (None: none runs); the Boards panel shows it at once."""
        self.monitor_port = device
        self.refresh_boards()

    def action_monitor(self):
        self._monitor(reset=False)

    def action_monitor_reset(self):
        self._monitor(reset=True)

    def action_stop(self):
        if self.ctx.ui.output is None:
            self.notify("nothing runs now", severity="warning")
            return
        self.ctx.ui.stop.set()
        self.notify(f"stopping {self.busy}")

    async def action_close_tab(self):
        tabs = self.query_one("#outputs", TabbedContent)
        if not tabs.active:
            return
        pane = tabs.get_pane(tabs.active)
        if pane.state == "running":
            self.notify(f"it is running: stop it first ({self.ctx.ui.stop_key})", severity="warning")
            return
        await tabs.remove_pane(pane.id)
        if tabs.tab_count == 0:
            tabs.display = False

    async def action_quit(self):
        if not self.busy:
            self.exit()
            return

        def answered(yes):
            if yes:
                self.ctx.ui.stop.set()
                self.exit()

        self.push_screen(ConfirmScreen(f"{self.busy} is running. Stop it and quit?"), answered)
