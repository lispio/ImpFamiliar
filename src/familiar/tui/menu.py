# SPDX-License-Identifier: Apache-2.0
"""The menus of the menu bar: what is in each, and the window of an open one."""

from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import OptionList
from textual.widgets.option_list import Option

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
