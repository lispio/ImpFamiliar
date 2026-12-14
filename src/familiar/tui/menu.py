# SPDX-License-Identifier: Apache-2.0
"""The bar at the top: the button of the menu, and the state (the profile, the project, how many boards are connected
and how many actions run); and the menu itself, in two steps: what it is about, then what to do."""

from textual.binding import Binding
from textual.containers import Horizontal
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, OptionList, Static
from textual.widgets.option_list import Option

# (title, items): an item is (action, label); the action is a method action_<name> of the app. A title with an action
# in place of the items does it at once.
MENUS = (
    ("Project", (("project", "Show the project"), ("project_create", "Create a configuration"),
                 ("outputs", "Outputs (list, remove)"))),
    ("Profile", (("profile", "Show the profile"), ("switch_profile", "Switch profile  p"),
                 ("profile_create", "Create a profile"))),
    ("Roles", (("roles", "Show the roles"), ("role_add", "Add a role"), ("role_help", "What a role means"),
               ("role_remove", "Remove a role"))),
    ("Boards", (("history", "History"),)),
    ("View", (("refresh", "Refresh  F5"), ("view_toggle", "Tabs or tiles  v"), ("zoom", "Zoom the output  z"),
              ("next_panel", "Scripts, pipelines  c"))),
    ("Settings", (("profile_path", "Set a folder (paths)"), ("config_check", "Check the configuration"),
                  ("trust", "Trust the configuration"), ("doctor", "Check the setup (doctor)"))),
    ("Help", (("keys", "Keys  F1"), ("about", "About familiar"))),
    ("Quit  q", "quit"),
)

MENU_WIDTH = 14  # of the button of the menu in the bar
NAME_SHOWN = 20  # characters of the name of a profile or a project in the bar


def short(name):
    return name if len(name) <= NAME_SHOWN else name[:NAME_SHOWN - 1] + "…"


class TopBar(Horizontal):
    """The menu on the left, the state on the right. A click on the profile switches it, on the project shows it. When
    the window is narrow, the boards are left out first, then the project."""

    DEFAULT_CSS = """
    TopBar { dock: top; height: 1; background: $panel; }
    TopBar .spacer { width: 1fr; }
    TopBar .state { width: auto; padding: 0 1; color: $text-muted; }
    """

    def __init__(self):
        super().__init__()
        self.texts = {}  # the id of each part of the state -> its text, "" for one that is not shown

    def compose(self):
        yield Button("≡ Menu  F2", id="bar-menu")
        yield Static(classes="spacer")
        for name in ("bar-profile", "bar-project"):
            button = Button("", id=name, classes="state")
            button.can_focus = False  # for the mouse: the keys are p and the menu
            yield button
        yield Static(id="bar-boards", classes="state", markup=False)
        yield Static(id="bar-running", classes="state", markup=False)

    def show(self, profile, project, boards, running):
        """project: its name or None; boards: how many are connected, None when it is not known; running: how many
        actions run."""
        self.texts = {"bar-profile": short(profile), "bar-project": short(project or "no project"),
                      "bar-boards": "" if boards is None else f"{boards} board{'' if boards == 1 else 's'}",
                      "bar-running": f"{running} running" if running else ""}
        self._fit()

    def on_resize(self):
        self._fit()

    def _fit(self):
        shown = {name: text for name, text in self.texts.items() if text}
        room = self.size.width - MENU_WIDTH
        for name in ("bar-boards", "bar-project"):
            if sum(len(text) + 4 for text in shown.values()) > room:  # 4: the spaces around it and the line before it
                shown.pop(name, None)
        for name in self.texts:
            part = self.query_one(f"#{name}")
            part.display = name in shown
            text = Content(("" if name == "bar-profile" else "│ ") + shown.get(name, ""))  # a name may hold [ ]
            if isinstance(part, Button):
                part.label = text
            else:
                part.update(text)


class MenuScreen(ModalScreen):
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
