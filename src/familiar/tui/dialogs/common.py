# SPDX-License-Identifier: Apache-2.0
"""The dialogs with a form: what is common to all of them (Dialog), and the ones of a profile, of the name of a tab, of
the outputs and of the options of a run. The others are with what they are about, in the modules next to this one:
board, paths, project, library, new_command and new_pipeline."""

import shlex

from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.widgets import Button, Checkbox, Input, SelectionList, Static

from ...common import runner
from ...common.errors import FamiliarError
from ..window import Window


class Dialog(Window):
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


class TabNameScreen(Dialog):
    """The name of a tab: dismissed with it (Enter, Save; it may be empty), or None (Esc, Cancel). taken: the
    names of the other tabs; a wrong name is told here and the dialog stays."""

    DEFAULT_CSS = """
    TabNameScreen #error { color: $error; height: auto; }
    """

    def __init__(self, title, taken, name=""):
        super().__init__()
        self.title_text, self.taken, self.old = title, taken, name

    def compose(self):
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Input(self.old, placeholder="e.g. monitors")
            yield Static(id="error", markup=False)
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self._done()

    def on_button_pressed(self, event):
        if event.button.id == "save":
            self._done()
        else:
            self.dismiss(None)

    def _done(self):
        name = self.query_one(Input).value.strip()
        if not name.isprintable():
            self.query_one("#error", Static).update("a name is text without control characters")
        elif name and name in self.taken:
            self.query_one("#error", Static).update(f"there is a tab {name} already")
        else:
            self.dismiss(name)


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
    """The options of a run (R) or of a monitor (o), as the command line has them: the arguments after -- (a run; the
    field is disabled for a command without args = true), --save [FILE], --duration TIME, a restart first (a monitor,
    as M). last: the fields of the last time (args, save, file, duration, reset). Dismissed with a dict: how (the
    button: run, dry or monitor), extra (None: no --; [] when the field is empty: no arguments, not default_args),
    save (None, "" for a new file, or the file), duration and duration_text, reset, tag (as --tag: None without
    one; only a command that keeps its build has the field), fields (to keep for the next time); or with None (Esc,
    Cancel). A wrong value is told here and the dialog stays."""

    DEFAULT_CSS = """
    OptionsScreen #error { color: $error; height: auto; }
    """

    def __init__(self, title, folder, last=None, args=None, monitor=False, script=False, keeps=None):
        """folder: where a save without a file goes, as shown; args: None for a monitor; True or False: the command
        takes arguments after -- or not; script: a script, not a command (it has no default_args); keeps: the
        command keeps its build (archive_flash or archive_info): only then the dialog has the field tag."""
        super().__init__()
        self.title_text, self.folder, self.last = title, folder, dict(last or {})
        self.args, self.monitor, self.script, self.keeps = args, monitor, script, keeps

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
            if self.keeps:
                yield Static("the tag of the build it keeps (empty: none)", classes="label", markup=False)
                yield Input(last.get("tag", ""), placeholder="e.g. v1.2", id="tag")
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
        if self.keeps:
            fields["tag"] = self.query_one("#tag", Input).value.strip()
        self.dismiss({"how": how, "extra": extra, "save": fields["file"] if fields["save"] else None,
                      "duration": duration, "duration_text": fields["duration"] or None,
                      "reset": fields.get("reset", False), "tag": fields.get("tag") or None, "fields": fields})


class PipelineOptionsScreen(Dialog):
    """The options of a run of a pipeline (R), as familiar pipeline run has them: --tag TAG (of the run and of every
    build it keeps) and --auto-archive. last: the fields of the last time (tag, auto_archive). Dismissed with a dict:
    how (run or dry), tag (None: none), auto_archive, fields (to keep for the next time); or with None (Esc,
    Cancel). The tag is checked when it runs, as on the command line."""

    def __init__(self, title, last=None):
        super().__init__()
        self.title_text, self.last = title, dict(last or {})

    def compose(self):
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Static("the tag of the run and of every build it keeps (empty: none)", classes="label",
                         markup=False)
            yield Input(self.last.get("tag", ""), placeholder="e.g. v1.2", id="tag")
            yield Checkbox("copy the run to the archive at its end, whatever the result (--auto-archive)",
                           self.last.get("auto_archive", False), id="auto_archive", classes="label")
            with Horizontal():
                yield Button("Run", id="run")
                yield Button("Dry run", id="dry")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self._done("run")

    def on_button_pressed(self, event):
        if event.button.id == "cancel":
            self.dismiss(None)
        else:
            self._done(event.button.id)

    def _done(self, how):
        fields = {"tag": self.query_one("#tag", Input).value.strip(),
                  "auto_archive": self.query_one("#auto_archive", Checkbox).value}
        self.dismiss({"how": how, "tag": fields["tag"] or None, "auto_archive": fields["auto_archive"],
                      "fields": fields})
