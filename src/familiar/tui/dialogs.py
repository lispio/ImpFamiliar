# SPDX-License-Identifier: Apache-2.0
"""The dialogs with a form: what is common to all of them (Dialog), and the ones of the profile, of the outputs and of
the options of a run. Those of a board are in familiar.tui.board, the one of a new project in familiar.tui.project."""

import shlex

from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, SelectionList, Static

from .. import runner
from ..errors import FamiliarError


class Dialog(ModalScreen):
    """A window with a form over the panels: its frame, title, fields and a row of buttons at the bottom; Esc closes it
    with None. Each dialog adds its fields and says what it is dismissed with."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    Dialog { align: center middle; }
    Dialog > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                        background: $surface; }
    Dialog .title { text-style: bold; margin-bottom: 1; }
    Dialog .label { margin-top: 1; }
    Dialog .hint { color: $text-muted; }
    Dialog OptionList, Dialog SelectionList { height: auto; max-height: 12; }
    Dialog Horizontal { height: auto; margin-top: 1; }
    Dialog Button { margin-right: 2; }
    """


class PathScreen(Dialog):
    """A folder of [paths] in the profile: its name (e.g. scripts) and the folder; dismissed with (name, folder)
    (Enter in the folder, Save; an empty folder takes the path away), or None (Esc, Cancel)."""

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


class ProfileScreen(Dialog):
    """A new profile: its name, the project folder and the configuration file (both may be empty); dismissed with
    (name, folder, file) (Enter in the last field, Create), or None (Esc, Cancel). values: what the fields hold."""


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


class OutputsScreen(Dialog):
    """The outputs of the commands (builds), a line each, to tick: dismissed with the list of the indexes of the ones
    to remove (Remove), or None (Esc, Close). Nothing is ticked at first; the app asks before it removes."""

    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = """
    OutputsScreen > Vertical { width: 110; }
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


class OptionsScreen(Dialog):
    """The options of a run (R) or of a monitor (o), as the command line has them: the arguments after -- (a run;
    the field only for a command with args = true), --save [FILE], --duration TIME, a restart first (a monitor, as
    M). last: the fields of the last time (args, save, file, duration, reset). Dismissed with a dict: how (the
    button: run, dry or monitor), extra (None: no --; [] when the field is empty: no arguments, not default_args),
    save (None, "" for a new file, or the file), duration and duration_text, reset, fields (to keep for the next
    time); or with None (Esc, Cancel). A wrong value is told here and the dialog stays."""

    DEFAULT_CSS = """
    OptionsScreen #error { color: $error; height: auto; }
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
