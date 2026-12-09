# SPDX-License-Identifier: Apache-2.0
"""The TUI application: the menu bar, its menus, the dialogs that show information, and the actions it runs.

Everything works with the mouse and with the keyboard: a click, or Tab and Enter; Esc closes a menu or a dialog.
An action runs in a worker thread, one at a time: its questions come as dialogs (TuiUi), its errors as notifications.
"""

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, OptionList, Static
from textual.widgets.option_list import Option

from .. import __version__, actions, log
from ..errors import FamiliarError
from .ui import TuiUi

# (key, title, items): an item is (action, label); the action is a method action_<name> of the app.
MENUS = (
    ("familiar", "Familiar", (("about", "About familiar"), ("quit", "Quit"))),
    ("profile", "Profile", (("profile", "Show the profile"), ("trust", "Trust the configuration"))),
    ("help", "Help", (("keys", "Keys"),)),
)

KEYS = (
    "q            quit",
    "F1           this list",
    "Tab          the next item (Shift+Tab: the one before)",
    "Enter        open a menu, choose an item",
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
    """
    BINDINGS = [("q", "quit", "Quit"), ("f1", "keys", "Keys")]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.ui = TuiUi(self)
        self.busy = None  # the name of the action that runs now

    def compose(self) -> ComposeResult:
        with Horizontal(id="menubar"):
            for key, title, _ in MENUS:
                yield Button(title, id=f"menu-{key}")
            yield Static(classes="spacer")
            yield Static(f"profile {self.ctx.profile}", id="where", markup=False)
        yield Vertical(id="main")  # the panels come here
        yield Footer()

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
                # As in the command line: the kind of the error in the log, its text (paths) only with --debug.
                self.ctx.log.error("tui: %s failed (%s)", name, type(e).__name__)
                self.ctx.log.debug("error: %s", e)
                self.call_from_thread(self._ended, None, (str(e), "error"))
                return
            self.call_from_thread(self._ended, lambda: done(result), None)

        self.run_worker(job, thread=True)  # anything but a FamiliarError is a bug: the app ends and shows it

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
