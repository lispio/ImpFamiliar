# SPDX-License-Identifier: Apache-2.0
"""The paths familiar works with, in one window: the folders of [paths] (builds, scripts, ...), of the saved outputs
of the histories and of the archive, where each one is set; and the dialog that changes one."""

from pathlib import Path
from typing import NamedTuple

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, OptionList, Static

from ...actions.act_script import is_scripts
from ..info import tilde
from .common import Dialog

NEW_PATH = "+ new path"


class Folder(NamedTuple):
    name: str
    path: str  # the folder used now
    source: str  # where it is set: default, project, profile, --path, user config
    value: str  # what is set in the file this window changes ("": nothing)
    shared: bool  # save, history, archive: in the user configuration, for every profile; the others: in the profile

    @property
    def about(self):
        """What it is for, and where a change goes."""
        what = {"builds": "where the builds go, {builds} in the commands",
                "wiring": "the drawings of the devices",
                "save": "the saved outputs without a file name; each profile has a folder of its own in it",
                "history": "the histories of the boards and of the pipelines",
                "archive": "the builds kept after every run of a command with archive_flash or archive_info"
                }.get(self.name)
        if not what:
            what = f"{{{self.name}}} in the commands" + (", and the panel Scripts" if is_scripts(self.name) else "")
        if self.source == "--path":
            return f"{what}\ngiven with --path: a change in the profile counts after a start without it"
        return f"{what}\nEnter: change it, " + ("for every profile (config.toml)" if self.shared else "in this profile")


def path_rows(data, profile_paths, user):
    """The rows of the window: data: the result of actions.act_config.check; profile_paths: [paths] of the profile;
    user: the user configuration."""
    used = data["paths"]
    if used is None:  # no project: only what the profile says
        used = {name: {"path": path, "from": "profile"} for name, path in profile_paths.items()}
    return ([Folder(name, entry["path"], entry["from"], profile_paths.get(name, ""), False)
             for name, entry in used.items()] +
            [Folder(name, entry["path"], entry["from"], user.get(name, {}).get("folder", ""), True)
             for name, entry in data["user_paths"].items()])


class PathsScreen(Dialog):
    """The folders, a line each, and under them what the highlighted one is for. Dismissed with the index of the one
    to change (Enter, a click), len(folders) for a new one, or None (Esc, Close). chosen: the name highlighted first."""

    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = """
    PathsScreen > Vertical { width: 110; }
    PathsScreen #about-path { height: 3; }
    """

    def __init__(self, profile, folders, chosen=None):
        super().__init__()
        self.profile, self.folders, self.chosen = profile, list(folders), chosen

    @property
    def lines(self):
        """The text of the list."""
        name, source = (max((len(text) for text in texts), default=0)
                        for texts in ([f.name for f in self.folders], [f.source for f in self.folders]))
        return [f"{f.name:<{name}}  {f.source:<{source}}  {tilde(f.path)}" +
                ("" if Path(f.path).is_dir() else "  (not there yet)") for f in self.folders] + [NEW_PATH]

    def compose(self):
        with Vertical():
            yield Static(f"the paths of profile {self.profile}: the name, where it is set, the folder",
                         classes="title", markup=False)
            yield OptionList(*self.lines, markup=False)
            yield Static(id="about-path", classes="hint label", markup=False)
            with Horizontal():
                yield Button("Close", id="close")

    def on_mount(self):
        options = self.query_one(OptionList)
        options.highlighted = next((i for i, f in enumerate(self.folders) if f.name == self.chosen), 0)
        options.focus()

    def on_option_list_option_highlighted(self, event):
        new = event.option_index == len(self.folders)
        self.query_one("#about-path", Static).update(
            "one more path in this profile, e.g. scripts_sd: {scripts_sd} in the commands" if new
            else self.folders[event.option_index].about)

    def on_option_list_option_selected(self, event):
        self.dismiss(event.option_index)

    def on_button_pressed(self, event):
        self.dismiss(None)


class PathScreen(Dialog):
    """Another folder for one of the list, or a new one (folder None: it asks for the name too). Dismissed with
    (name, folder) (Enter in the folder, Save; an empty folder: what was set is taken away), or None (Esc, Cancel).
    typed: (name, folder) to start with, after an error."""

    def __init__(self, profile, folder=None, typed=None):
        super().__init__()
        self.profile, self.folder = profile, folder
        self.typed = typed or (("", "") if folder is None else (folder.name, tilde(folder.value)))

    def compose(self):
        folder = self.folder
        with Vertical():
            if folder is None:
                yield Static(f"a new path in profile {self.profile}", classes="title", markup=False)
                yield Input(self.typed[0], placeholder="the name, e.g. scripts, or scripts_sd for one more folder",
                            id="name")
            else:
                where = "for every profile" if folder.shared else f"in profile {self.profile}"
                yield Static(f"the path {folder.name}, {where}", classes="title", markup=False)
                yield Static(f"now: {tilde(folder.path)} (from {folder.source})\nan empty field: as if it was not set "
                             "here", classes="hint", markup=False)
                if folder.name == "history" and folder.shared:
                    yield Static("the history until now is not moved: it stays in its folder and is not shown any more",
                                 classes="hint", markup=False)
            yield Input(self.typed[1], placeholder="the folder, e.g. ~/dev/scripts; it must be there", id="folder")
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query(Input).first().focus()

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
        name = self.query_one("#name", Input).value.strip() if self.folder is None else self.folder.name
        self.dismiss((name, self.query_one("#folder", Input).value.strip()))
