# SPDX-License-Identifier: Apache-2.0
"""A new command (familiar command create): the window with its name, the group it is shown in, what it is, and
the command itself, pasted as it works in the terminal. What it says is checked by the core, when it is saved."""

from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.widgets import Button, Input, RadioButton, RadioSet, Select, Static, TextArea

from ..info import tilde
from ..ui import ConfirmScreen
from .board import NEW_ROLE, NO_ROLE
from .common import Dialog

KINDS = ("build", "flash", "other")
FLASH_STOPS = "The board restarts with the new firmware: what runs on it stops."


class CommandScreen(Dialog):
    """save(fields, written): the app checks the fields (text: the command; the rest: as actions.act_command.create
    takes them) and shows what would be written; it calls written() when it is, and the window closes. An error is
    told here (error): nothing typed is lost. workdir: where the command will run; kind: the one of KINDS chosen at
    the start; roles: {role: what it means} to choose from; new_roles: whether "+ new role" is one of them (not
    when the project gives its roles); role: the one chosen at the start (that of the board), or None. A new role
    is in new_roles_chosen, {name: what it means}, until the app defines it, with the command. entry: a command that
    is there, to change ({"name", "group", "help", "interrupts", "text"}); its name stays, and an empty group is
    none."""

    BINDINGS = [("escape", "leave", "Cancel")]
    DEFAULT_CSS = """
    CommandScreen > Vertical { width: 110; max-height: 100%; overflow-y: auto; padding: 0 2; }
    CommandScreen Horizontal { margin-top: 0; }
    CommandScreen Input { width: 1fr; }
    CommandScreen #about { width: 2fr; }
    CommandScreen #role { width: 1fr; }
    CommandScreen RadioSet { layout: horizontal; width: auto; height: auto; }
    CommandScreen RadioSet RadioButton { width: auto; margin-right: 1; }
    CommandScreen TextArea { height: 5; }
    CommandScreen #error { color: $error; height: auto; }
    CommandScreen Button { min-width: 0; margin-right: 1; }
    """

    def __init__(self, workdir, save, kind="build", roles=None, new_roles=True, role=None, entry=None):
        super().__init__()
        self.entry, self.first_fields = entry, None
        self.workdir, self.save, self.first_kind = workdir, save, kind
        self.roles, self.new_roles, self.first_role = dict(roles or {}), new_roles, role
        self.new_roles_chosen = {}
        if role and role not in self.roles:  # the board has a role no longer defined: it can still be chosen
            self.roles[role] = ""

    def compose(self):
        with Vertical():
            entry = self.entry or {}
            yield Static(f"command {entry['name']}" if entry else "a new command", classes="title", markup=False)
            with Horizontal():
                yield Input(entry.get("name", ""), placeholder="its name, e.g. nrf-build", id="name",
                            disabled=bool(entry))
                yield Input(entry.get("group", ""), id="group")
                yield Input(entry.get("help", ""), placeholder="what it does (may be empty)", id="about")
                yield Select(self._role_options(), prompt="role", allow_blank=False, id="role",
                             value=self.first_role or NO_ROLE)
            with Horizontal():
                yield RadioSet(*(RadioButton(kind, value=kind == self.first_kind) for kind in KINDS))
                yield Input(entry.get("interrupts") or FLASH_STOPS,
                            placeholder="what happens to the board (empty: it is not asked before)", id="interrupts")
            yield Static(f"the command, as in the terminal; it runs in {tilde(self.workdir)}", classes="hint",
                         markup=False)
            yield TextArea(entry.get("text", ""), highlight_cursor_line=False)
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
        self.query_one("#group" if self.entry else "#name").focus()
        self.first_fields = self._fields()

    def _show_kind(self, kind):
        """A flash says what happens to the board; the kind is the group, when none is given."""
        self.kind = kind
        self.query_one("#interrupts").display = kind == "flash"
        empty = "none" if self.entry else None if kind == "other" else kind
        self.query_one("#group", Input).placeholder = "its group" + (f" (empty: {empty})" if empty else "")

    def on_radio_set_changed(self, event):
        self._show_kind(KINDS[event.index])

    def error(self, text):
        self.query_one("#error", Static).update(tilde(text))

    def _role_options(self):
        """(no role), the roles with what they mean, and + new role when it may be one."""
        return ([(Content("(no role)"), NO_ROLE)]
                + [(Content(f"role {name}: {meaning}" if meaning else f"role {name}"), name)
                   for name, meaning in self.roles.items()]
                + ([(Content("+ new role"), NEW_ROLE)] if self.new_roles else []))

    def add_role(self, name, meaning):
        """A new role from its dialog: chosen, and defined by the app only when the command is written."""
        self.roles[name], self.new_roles_chosen[name] = meaning, meaning
        select = self.query_one("#role", Select)
        select.set_options(self._role_options())
        select.value = name

    def _role(self):
        found = self.query_one("#role", Select).value
        return None if found in (NO_ROLE, Select.NULL) else found

    def _value(self, name):
        return self.query_one(f"#{name}", Input).value.strip()

    def _fields(self):
        return {"name": self._value("name"), "text": self.query_one(TextArea).text, "about": self._value("about"),
                "group": self._value("group") if self.entry else
                self._value("group") or (None if self.kind == "other" else self.kind),
                "interrupts": (self._value("interrupts") or None) if self.kind == "flash" else None,
                "role": self._role()}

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
        unchanged = self._fields() == self.first_fields if self.entry else not self.query_one(TextArea).text.strip()
        if unchanged:
            self.dismiss(None)
            return
        lost = "The changes are lost." if self.entry else "The new command is lost."
        self.app.push_screen(ConfirmScreen(f"Leave without saving? {lost}"),
                             lambda yes: self.dismiss(None) if yes else None)
