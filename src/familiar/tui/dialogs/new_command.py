# SPDX-License-Identifier: Apache-2.0
"""A new command (familiar command create): the window with its name, the group it is shown in, what it is, and
the command itself, pasted as it works in the terminal. What it says is checked by the core, when it is saved."""

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, RadioButton, RadioSet, Static, TextArea

from ..info import tilde
from ..ui import ConfirmScreen
from .common import Dialog

KINDS = ("build", "flash", "other")
FLASH_STOPS = "The board restarts with the new firmware: what runs on it stops."


class CommandScreen(Dialog):
    """save(fields, written): the app checks the fields (text: the command; the rest: as actions.act_command.create
    takes them) and shows what would be written; it calls written() when it is, and the window closes. An error is
    told here (error): nothing typed is lost. workdir: where the command will run; kind: the one of KINDS chosen at
    the start."""

    BINDINGS = [("escape", "leave", "Cancel")]
    DEFAULT_CSS = """
    CommandScreen > Vertical { width: 110; max-height: 100%; overflow-y: auto; padding: 0 2; }
    CommandScreen Horizontal { margin-top: 0; }
    CommandScreen Input { width: 1fr; }
    CommandScreen #about { width: 2fr; }
    CommandScreen RadioSet { layout: horizontal; width: auto; height: auto; }
    CommandScreen RadioSet RadioButton { width: auto; margin-right: 1; }
    CommandScreen TextArea { height: 5; }
    CommandScreen #error { color: $error; height: auto; }
    CommandScreen Button { min-width: 0; margin-right: 1; }
    """

    def __init__(self, workdir, save, kind="build"):
        super().__init__()
        self.workdir, self.save, self.first_kind = workdir, save, kind

    def compose(self):
        with Vertical():
            yield Static("a new command", classes="title", markup=False)
            with Horizontal():
                yield Input(placeholder="its name, e.g. nrf-build", id="name")
                yield Input(id="group")
                yield Input(placeholder="what it does (may be empty)", id="about")
            with Horizontal():
                yield RadioSet(*(RadioButton(kind, value=kind == self.first_kind) for kind in KINDS))
                yield Input(FLASH_STOPS, placeholder="what happens to the board (empty: it is not asked before)",
                            id="interrupts")
            yield Static(f"the command, as in the terminal; it runs in {tilde(self.workdir)}", classes="hint",
                         markup=False)
            yield TextArea(highlight_cursor_line=False)
            yield Static("{port}: serial port (esptool); {probe}: USB number (J-Link, ST-Link)", classes="hint",
                         markup=False)
            yield Static(id="error", markup=False)
            with Horizontal():
                yield Button("Insert {port}", id="port")
                yield Button("Insert {probe}", id="probe")
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self._show_kind(self.first_kind)
        self.query_one("#name").focus()

    def _show_kind(self, kind):
        """A flash says what happens to the board; the kind is the group, when none is given."""
        self.kind = kind
        self.query_one("#interrupts").display = kind == "flash"
        self.query_one("#group", Input).placeholder = "its group" +("" if kind == "other" else f" (empty: {kind})")

    def on_radio_set_changed(self, event):
        self._show_kind(KINDS[event.index])

    def error(self, text):
        self.query_one("#error", Static).update(tilde(text))

    def _value(self, name):
        return self.query_one(f"#{name}", Input).value.strip()

    def _fields(self):
        return {"name": self._value("name"), "text": self.query_one(TextArea).text, "about": self._value("about"),
                "group": self._value("group") or (None if self.kind == "other" else self.kind),
                "interrupts": (self._value("interrupts") or None) if self.kind == "flash" else None}

    def on_input_submitted(self, event):
        self.focus_next()

    def on_button_pressed(self, event):
        key = event.button.id
        if key in ("port", "probe"):
            text = self.query_one(TextArea)
            text.insert(f"{{{key}}}")
            text.focus()
        elif key == "save":
            self.error("")
            self.save(self._fields(), lambda: self.dismiss(None))
        else:
            self.action_leave()

    def action_leave(self):
        if not self.query_one(TextArea).text.strip():
            self.dismiss(None)
            return
        self.app.push_screen(ConfirmScreen("Leave without saving? The new command is lost."),
                             lambda yes: self.dismiss(None) if yes else None)
