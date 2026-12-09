# SPDX-License-Identifier: Apache-2.0
"""The details of a board (actions.board.details) and the dialog that writes its note."""

from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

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
    elif data["board"] or data["port"]:
        identifier = "hidden: start familiar with --debug to see it"
    else:
        identifier = "-"
    type_text = data["type"] or "-"
    if data["type_help"]:
        type_text += f": {data['type_help']}"
    lines = [
        f"board:       {name}",
        f"type:        {type_text}",
        f"role:        {data['role'] or '-'} (in profile {profile})",
        f"state:       {board_state(data)}",
        f"port:        {data['port'] or '-'}",
        f"maker:       {data['manufacturer'] or '-'}",
        f"USB:         {data['usb'] or '-'}",
        f"identified:  {ID_KINDS.get(data['id_kind'], '-')}",
    ]
    if data["id_hint"]:
        lines.append(f"read the id: {data['id_hint']}")
    lines += [f"id:          {identifier}", f"note:        {data['note'] or '-'}"]
    if not data["board"]:
        lines += ["", f"A note needs the board in the collection: familiar board add NAME --port {data['port']}"]
    return lines


class BoardScreen(ModalScreen):
    """The details of a board: dismissed with "edit" (Edit note), or None (Close, Esc)."""

    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = """
    BoardScreen { align: center middle; }
    BoardScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                             background: $surface; }
    BoardScreen .title { text-style: bold; margin-bottom: 1; }
    BoardScreen Horizontal { height: auto; margin-top: 1; }
    BoardScreen Button { margin-right: 2; }
    """

    def __init__(self, title, lines, editable):
        super().__init__()
        self.title_text, self.lines, self.editable = title, list(lines), editable

    def compose(self):
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Static("\n".join(self.lines), markup=False)
            with Horizontal():
                if self.editable:
                    yield Button("Edit note", id="edit")
                yield Button("Close", id="close")

    def on_mount(self):
        self.query_one("#close").focus()

    def on_button_pressed(self, event):
        self.dismiss("edit" if event.button.id == "edit" else None)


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
