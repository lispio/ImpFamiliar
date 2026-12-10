# SPDX-License-Identifier: Apache-2.0
"""The details of a board (actions.board.details) and the dialogs that add a board, set its role and its extra roles,
write its note."""

from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, SelectionList, Static
from textual.widgets.option_list import Option

from ..boards import NOTE_MAX
from .panels import board_state

ID_KINDS = {"usb-serial": "the USB serial number: the board presents itself",
            "ask": "none over USB: familiar asks which board it is (familiar board identify reads it)"}


def board_lines(data, profile):
    """The lines of the details of a board, as actions.board.details gives them."""
    if data["board"]:
        name = data["board"]
    elif data["candidates"]:
        name = f"one of {', '.join(data['candidates'])} (it does not present itself)"
    else:
        name = "unknown board"
    if data["id"] is not None:
        identifier = data["id"]
    elif data["has_id"]:
        identifier = "hidden: Show id (i) shows it here"
    else:
        identifier = "-"
    type_text = data["type"] or "-"
    if data["type_help"]:
        type_text += f": {data['type_help']}"
    lines = [
        f"board:       {name}",
        f"type:        {type_text}",
        f"role:        {data['role'] or '-'}{': ' + data['role_help'] if data['role_help'] else ''} (in profile {profile})",
        f"extra roles: {', '.join(data['extra_roles']) or '-'}",
        f"state:       {board_state(data)}",
        f"port:        {data['port'] or '-'}",
        f"maker:       {data['manufacturer'] or '-'}",
        f"USB:         {data['usb'] or '-'}",
        f"identified:  {ID_KINDS.get(data['id_kind'], '-')}",
    ]
    if data["id_hint"]:
        lines.append(f"read the id: {data['id_hint']}")
    lines += [f"id:          {identifier}", f"note:        {data['note'] or '-'}"]
    if not data["board"] and data["has_id"]:
        lines += ["", "Add board (a) puts it in your collection, with a role; then it can have a note."]
    elif not data["board"] and data["port"]:
        lines += ["", "It does not present itself: add it in the command line with its identifier:",
                  f"familiar board add NAME --port {data['port']} --id ID  (familiar board identify reads it)"]
    return lines


def presents_itself(data):
    """An unknown board the TUI can add: it gives its identifier over USB."""
    return not data["board"] and data["has_id"]


NO_ROLE = ".none"  # the id of the option "(no role)": a role name never has a dot


def role_of(option):
    """The role of a chosen option: "" for no role."""
    return "" if option.id == NO_ROLE else option.id


def role_options(roles):
    """The options of a choice of role: no role first, then the roles of the project with what they mean."""
    return [Option("(no role)", id=NO_ROLE)] + [Option(f"{name}: {meaning}" if meaning else name, id=name)
                                           for name, meaning in roles.items()]


class BoardScreen(ModalScreen):
    """The details of a board: dismissed with the id of the button (buttons: (id, label), e.g. "add", "role",
    "edit"), or None (Close, Esc). reveal: a function that gives the lines with the identifier (Show id, i), or None
    when there is none to show or it is shown already."""

    BINDINGS = [("escape", "dismiss", "Close"), ("i", "show_id", "Show id")]
    DEFAULT_CSS = """
    BoardScreen { align: center middle; }
    BoardScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                             background: $surface; }
    BoardScreen .title { text-style: bold; margin-bottom: 1; }
    BoardScreen Horizontal { height: auto; margin-top: 1; }
    BoardScreen Button { margin-right: 1; min-width: 0; }  /* up to six buttons: each as wide as its label */
    """

    def __init__(self, title, lines, buttons=(), reveal=None):
        super().__init__()
        self.title_text, self.lines, self.buttons, self.reveal = title, list(lines), list(buttons), reveal

    def compose(self):
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Static("\n".join(self.lines), id="lines", markup=False)
            with Horizontal():
                for button_id, label in self.buttons:
                    yield Button(label, id=button_id)
                if self.reveal:
                    yield Button("Show id", id="show-id")
                yield Button("Close", id="close")

    def on_mount(self):
        self.query_one("#close").focus()

    def on_button_pressed(self, event):
        if event.button.id == "show-id":
            self.action_show_id()
            return
        self.dismiss(None if event.button.id == "close" else event.button.id)

    def action_show_id(self):
        """The identifier in this window only: closed, it is hidden again."""
        if not self.reveal:
            return
        lines = self.reveal()
        if lines is None:  # it could not be read (e.g. the board went away): the app has said why
            return
        self.lines, self.reveal = lines, None
        self.query_one("#lines", Static).update("\n".join(lines))
        self.query_one("#show-id").remove()
        self.query_one("#close").focus()


class NoteScreen(ModalScreen):
    """The note of a board in a field: dismissed with the text (Enter, Save; empty: no note), or None (Esc)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    NoteScreen { align: center middle; }
    NoteScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                            background: $surface; }
    NoteScreen .title { text-style: bold; margin-bottom: 1; }
    NoteScreen Horizontal { height: auto; margin-top: 1; }
    NoteScreen Button { margin-right: 2; }
    """

    def __init__(self, name, note):
        super().__init__()
        self.board_name, self.note = name, note

    def compose(self):
        with Vertical():
            yield Static(f"note of board {self.board_name}: one line, at most {NOTE_MAX} characters; empty takes "
                         "it away", classes="title", markup=False)
            yield Input(self.note, max_length=NOTE_MAX, placeholder="e.g. loose USB socket")
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self.dismiss(event.value)

    def on_button_pressed(self, event):
        self.dismiss(self.query_one(Input).value if event.button.id == "save" else None)


class RoleScreen(ModalScreen):
    """The role of a board: dismissed with the role ("" for no role), or None (Esc). Without roles in the project,
    any name: a field instead of the list."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    RoleScreen { align: center middle; }
    RoleScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                            background: $surface; }
    RoleScreen .title { text-style: bold; margin-bottom: 1; }
    RoleScreen OptionList { height: auto; max-height: 12; }
    """

    def __init__(self, name, roles, current):
        super().__init__()
        self.board_name, self.roles, self.current = name, roles, current

    def compose(self):
        with Vertical():
            yield Static(f"role of board {self.board_name} in this profile", classes="title", markup=False)
            if self.roles:
                yield OptionList(*role_options(self.roles))
            else:
                yield Input(self.current or "", placeholder="a role: letters, digits, - and _; empty: no role")

    def on_mount(self):
        if self.roles:
            options = self.query_one(OptionList)
            keys = [""] + list(self.roles)
            options.highlighted = keys.index(self.current) if self.current in keys else 0
            options.focus()
        else:
            self.query_one(Input).focus()

    def on_option_list_option_selected(self, event):
        self.dismiss(role_of(event.option))

    def on_input_submitted(self, event):
        self.dismiss(event.value.strip())


class ExtraRolesScreen(ModalScreen):
    """The extra roles of a board: dismissed with the list of them (Save; empty: none), or None (Esc, Cancel). The
    roles of the project but the main one, to tick; without roles in the project, any names in a field."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    ExtraRolesScreen { align: center middle; }
    ExtraRolesScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                                  background: $surface; }
    ExtraRolesScreen .title { text-style: bold; margin-bottom: 1; }
    ExtraRolesScreen SelectionList { height: auto; max-height: 12; }
    ExtraRolesScreen Horizontal { height: auto; margin-top: 1; }
    ExtraRolesScreen Button { margin-right: 2; }
    """

    def __init__(self, name, roles, main, current):
        super().__init__()
        self.board_name, self.main, self.current = name, main, list(current)
        self.roles = {r: meaning for r, meaning in roles.items() if r != main}

    def compose(self):
        with Vertical():
            yield Static(f"extra roles of board {self.board_name} (role {self.main}) in this profile: chosen "
                         "only with --extra", classes="title", markup=False)
            if self.roles:
                yield SelectionList(*((f"{r}: {meaning}" if meaning else r, r, r in self.current)
                                      for r, meaning in self.roles.items()))
            else:
                yield Input(" ".join(self.current), placeholder="roles, with spaces between; empty: none")
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        (self.query_one(SelectionList) if self.roles else self.query_one(Input)).focus()

    def _chosen(self):
        if self.roles:
            return list(self.query_one(SelectionList).selected)
        return self.query_one(Input).value.replace(",", " ").split()

    def on_input_submitted(self, event):
        self.dismiss(self._chosen())

    def on_button_pressed(self, event):
        self.dismiss(self._chosen() if event.button.id == "save" else None)


class AddBoardScreen(ModalScreen):
    """A name and a role for an unknown board: dismissed with (name, role; "" for no role), or None (Esc).
    Enter in the name, or a role chosen in the list, adds it."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    AddBoardScreen { align: center middle; }
    AddBoardScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                                background: $surface; }
    AddBoardScreen .title { text-style: bold; margin-bottom: 1; }
    AddBoardScreen .label { margin-top: 1; }
    AddBoardScreen OptionList { height: auto; max-height: 12; }
    AddBoardScreen Horizontal { height: auto; margin-top: 1; }
    AddBoardScreen Button { margin-right: 2; }
    """

    def __init__(self, port, roles):
        super().__init__()
        self.port, self.roles = port, roles

    def compose(self):
        with Vertical():
            yield Static(f"add the board on {self.port} to your collection", classes="title", markup=False)
            yield Static("name: letters, digits, - and _; it goes to the logs, so not its MAC", markup=False)
            yield Input(placeholder="e.g. xiao-2", id="name")
            yield Static("role in this profile:", classes="label", markup=False)
            if self.roles:
                yield OptionList(*role_options(self.roles))
            else:
                yield Input(placeholder="a role, or empty: no role", id="role")
            with Horizontal():
                yield Button("Add", id="add")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        if self.roles:
            self.query_one(OptionList).highlighted = 0
        self.query_one("#name", Input).focus()

    def _role(self):
        if self.roles:
            options = self.query_one(OptionList)
            return role_of(options.get_option_at_index(options.highlighted or 0))
        return self.query_one("#role", Input).value.strip()

    def _add(self):
        self.dismiss((self.query_one("#name", Input).value.strip(), self._role()))

    def on_input_submitted(self, event):
        self._add()

    def on_option_list_option_selected(self, event):
        self._add()

    def on_button_pressed(self, event):
        if event.button.id == "add":
            self._add()
        else:
            self.dismiss(None)
