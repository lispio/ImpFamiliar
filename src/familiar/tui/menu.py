# SPDX-License-Identifier: Apache-2.0
"""The bar at the top: the button of the menu, the tabs (familiar.tui.tabs), and the state (the profile, the project,
how many boards are connected and how many actions run); and the menu itself, in two steps: what it is about, then
what to do."""

from textual.binding import Binding
from textual.containers import Horizontal
from textual.content import Content
from textual.widgets import Button, OptionList, Static
from textual.widgets.option_list import Option

from .tabs import MAX_TABS
from .window import Window

# (title, items): an item is (action, label); the action is a method action_<name> of the app. A title with an action
# in place of the items does it at once.
MENUS = (
    ("Project", (("project", "Show the project"), ("project_create", "Create a configuration"),
                 ("command_create", "New command"), ("command_edit", "Edit the command  e"),
                 ("command_remove", "Remove the command  Delete"), ("pipeline_create", "New pipeline"),
                 ("pipeline_edit", "Edit the pipeline  e"), ("pipeline_remove", "Remove the pipeline  Delete"),
                 ("outputs", "Outputs (list, remove)"), ("builds", "Builds  b"))),
    ("Profile", (("profile", "Show the profile"), ("switch_profile", "Switch profile  p"),
                 ("profile_create", "Create a profile"))),
    ("Roles", (("roles", "Show the roles"), ("role_add", "Add a role"), ("role_help", "What a role means"),
               ("role_remove", "Remove a role"))),
    ("Boards", (("history", "History"),)),
    ("Library", "library"),
    ("View", (("refresh", "Refresh  F5"), ("zoom", "Zoom the output  z"),
              ("move_output", "Move the output to a tab  t"),
              ("rename_tab", "Rename the tab"), ("close_ended", "Close what ended  X"),
              ("outputs_in_tabs", "Outputs in tabs, or in Main"),
              ("next_panel", "Scripts, pipelines  c"))),
    ("Settings", (("paths", "Paths"), ("config_check", "Check the configuration"),
                  ("trust", "Trust the configuration"), ("doctor", "Check the setup (doctor)"))),
    ("Help", (("keys", "Keys  F1"), ("about", "About familiar"))),
    ("Quit  q", "quit"),
)

MENU_WIDTH = 14  # of the button of the menu in the bar
NAME_SHOWN = 20  # characters of the name of a tab, a profile or a project in the bar
BLINK_S = 0.6


def short(name):
    return name if len(name) <= NAME_SHOWN else name[:NAME_SHOWN - 1] + "…"


class TopBar(Horizontal):
    """The menu on the left, then the tabs, the state on the right. A click on a tab shows it, on the profile switches
    it, on the project shows it. When the window is narrow, the state is left out part by part (STATE, from the end),
    then the names of the tabs that are not shown: their numbers stay."""

    STATE = ("bar-profile", "bar-running", "bar-project", "bar-boards")
    DEFAULT_CSS = """
    TopBar { dock: top; height: 1; background: $panel; }
    TopBar .spacer { width: 1fr; }
    TopBar .state { width: auto; padding: 0 1; color: $text-muted; }
    """

    def __init__(self):
        super().__init__()
        self.texts = {}  # the id of each part of the state -> its text, "" for one that is not shown
        self.tabs, self.tab = [], None
        self.lit = True  # the dots that blink are there now

    def compose(self):
        yield Button("≡ Menu  F2", id="bar-menu")
        for number in range(MAX_TABS):
            yield self._button(f"bar-tab-{number}", "tab")
        yield Static(classes="spacer")
        for name in ("bar-profile", "bar-project"):
            yield self._button(name, "state")
        yield Static(id="bar-boards", classes="state", markup=False)
        yield Static(id="bar-running", classes="state", markup=False)

    @staticmethod
    def _button(name, kind):
        button = Button("", id=name, classes=kind)
        button.can_focus = False  # for the mouse: the keys are 0 to 9, p and the menu
        return button

    def on_mount(self):
        self.set_interval(BLINK_S, self._blink)

    def _blink(self):
        """The dot of a tab where something failed while another one was shown, until the user goes there."""
        if any(tab.alert for tab in self.tabs) or not self.lit:
            self.lit = not self.lit
            self._fit()

    def show(self, profile, project, boards, running):
        """project: its name or None; boards: how many are connected, None when it is not known; running: how many
        actions run."""
        self.texts = {"bar-profile": short(profile), "bar-project": short(project or "no project"),
                      "bar-boards": "" if boards is None else f"{boards} board{'' if boards == 1 else 's'}",
                      "bar-running": f"{running} running" if running else ""}
        self._fit()

    def show_tabs(self, tabs, tab):
        """tabs: every Tab; tab: the one shown."""
        self.tabs, self.tab = list(tabs), tab
        self._fit()

    def on_resize(self):
        self._fit()

    def _fit(self):
        tabs = {tab.number: f"{tab.number}: {short(tab.name)}".rstrip() for tab in self.tabs}
        state = {name: self.texts[name] for name in self.STATE if self.texts.get(name)}

        def too_wide():  # 4: the spaces around a text and the line before it; 2: a dot
            return (MENU_WIDTH + sum(len(text) + 4 for text in (*tabs.values(), *state.values()))
                    + 2 * sum(tab.dot is not None for tab in self.tabs)) > self.size.width

        while state and too_wide():
            state.popitem()
        if too_wide():
            tabs = {number: text if number == self.tab.number else str(number) for number, text in tabs.items()}
        found = {tab.number: tab for tab in self.tabs}
        for number in range(MAX_TABS):
            button, tab = self.query_one(f"#bar-tab-{number}", Button), found.get(number)
            button.display = tab is not None
            if tab is not None:
                button.set_class(tab is self.tab, "shown")
                button.label = ""  # Textual sees only a change of the text, not of the colour of the dot
                button.label = Content.assemble("│ ", tabs[number], self._dot(tab))
        for name in self.texts:
            part = self.query_one(f"#{name}")
            part.display = name in state
            text = Content(("" if name == "bar-profile" else "│ ") + state.get(name, ""))  # a name may hold [ ]
            if isinstance(part, Button):
                part.label = text
            else:
                part.update(text)

    def _dot(self, tab):
        if tab.dot is None:
            return ""
        return (" ●" if self.lit or not tab.alert else "  ", "$error" if tab.dot == "failed" else "$foreground")


class MenuScreen(Window):
    """The menu under its button: on the left what it is about, on the right what can be done with the highlighted
    one. Right or Enter goes in, Left or Esc goes back; Esc on the left, or a click elsewhere, closes it. Dismissed
    with the chosen action, or None."""

    BINDINGS = [("escape", "back", "Close"), Binding("right", "enter", "Open", show=False),
                Binding("left", "leave", "Back", show=False), ("f2", "dismiss", "Close")]
    DEFAULT_CSS = """
    MenuScreen { align: left top; }
    MenuScreen Horizontal { width: auto; height: auto; offset: 0 1; }
    MenuScreen OptionList { height: auto; max-height: 20; border: round $primary; }
    MenuScreen OptionList:focus { border: round $accent; }
    MenuScreen #titles { width: 16; }
    MenuScreen #items { width: 32; }
    """

    def __init__(self):
        super().__init__()
        self.shown = None  # the number of the title whose items are on the right

    def compose(self):
        with Horizontal():
            yield OptionList(*(title if isinstance(items, str) else f"{title:<10}▸" for title, items in MENUS),
                             id="titles", markup=False)
            yield OptionList(id="items", markup=False)

    def on_mount(self):
        self._show(0)
        self._titles.highlighted = 0
        self._titles.focus()

    @property
    def _titles(self):
        return self.query_one("#titles", OptionList)

    @property
    def _items(self):
        return self.query_one("#items", OptionList)

    def _show(self, number):
        """The items of a title on the right; nothing there for one that is an action itself."""
        if number == self.shown:
            return
        self.shown, found = number, MENUS[number][1]
        self._items.clear_options()
        self._items.display = not isinstance(found, str)
        if self._items.display:
            self._items.add_options([Option(label, id=action) for action, label in found])
            self._items.highlighted = None  # nothing is chosen there yet

    def on_option_list_option_highlighted(self, event):
        if event.option_list.id == "titles":
            self._show(self._titles.highlighted)  # of now: an event may come late

    def on_option_list_option_selected(self, event):
        if event.option_list.id == "items":
            self.dismiss(event.option.id)
        else:
            self.action_enter()

    def action_enter(self):
        if not self._titles.has_focus:
            return
        number = self._titles.highlighted
        if isinstance(MENUS[number][1], str):
            self.dismiss(MENUS[number][1])
            return
        self._show(number)
        self._items.highlighted = 0
        self._items.focus()

    def action_leave(self):
        self._items.highlighted = None
        self._titles.focus()

    def action_back(self):
        if self._items.has_focus:
            self.action_leave()
        else:
            self.dismiss(None)

    def on_click(self, event):
        if not any(menu.display and menu.region.contains(event.screen_x, event.screen_y)
                   for menu in (self._titles, self._items)):
            self.dismiss(None)
