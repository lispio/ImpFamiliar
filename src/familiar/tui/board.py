# SPDX-License-Identifier: Apache-2.0
"""The details of a board (actions.board.details) and the dialogs that add a board, set its role and its extra roles,
write its note, rename it, add a role or change what it means."""

from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content  # a text as it is: it may hold [ ]
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, SelectionList, Static
from textual.widgets.option_list import Option

from .. import actions
from ..boards import NOTE_MAX
from .info import InfoScreen, Row, Section
from .panels import board_state
from .pipeline import RUNS_SHOWN, run_rows

ID_KINDS = {"usb-serial": "the USB serial number: the board presents itself",
            "ask": "none over USB: familiar asks which board it is (familiar board identify reads it)"}


def board_sections(data):
    """The details of a board, as actions.board.details gives them, for an InfoScreen."""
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
        identifier = None
    ids = [Row("identified", ID_KINDS.get(data["id_kind"]))]
    if data["id_hint"]:
        ids.append(Row("read the id", data["id_hint"]))
    sections = [
        Section("BOARD", (Row("board", name), Row("type", data["type"] or None, data["type_help"] or None),
                          Row("role", data["role"] or None),
                          Row("extra roles", ", ".join(data["extra_roles"]) or None),
                          Row("note", data["note"] or None))),
        Section("CONNECTION", (Row("state", board_state(data)), Row("port", data["port"] or None),
                               Row("maker", data["manufacturer"] or None), Row("USB", data["usb"] or None))),
    ]
    if data["board"]:
        run, used, shown = data["last_run"], data["last_used"], actions.history.time_text
        sections.append(Section("HISTORY", (
            Row("last run", f"{actions.history.run_text(run)}, {shown(run['time'])}" if run else None),
            Row("last used", shown(used) if used else None))))
    sections.append(Section("IDENTIFIER", (*ids, Row("id", identifier))))
    if not data["board"] and data["has_id"]:
        sections.append(Section("TO ADD IT", (
            "Add board (a) puts it in your collection, with a role; then it can have a note.",)))
    elif not data["board"] and data["port"]:
        sections.append(Section("TO ADD IT", (
            "It does not present itself: add it in the command line with its identifier:",
            f"familiar board add NAME --port {data['port']} --id ID  (familiar board identify reads it)")))
    return sections


HISTORY_SHOWN = 100  # events in a tab of the history; the command line shows as many as it is asked for
_COLOURS = {"ok": "ok", "failed": "problem", "disconnected": "problem"}


def history_rows(events, with_board, with_project):
    """Events (actions.history.show) as rows: the time, what was done and how it ended, where."""
    rows = []
    for event in events[:HISTORY_SHOWN]:
        what = actions.history.what(event) + (f": {event['result']}" if event["result"] else "")
        rows.append(Row(actions.history.time_text(event["time"]), f"{event['board']}  {what}" if with_board else what,
                        actions.history.where(event, with_project), _COLOURS.get(event["result"])))
    return tuple(rows)


def history_screen(events, project, name=None, runs=None):
    """The window of the history: what was done with the boards in the project of now, then everything, in a tab each;
    without a project only everything. name: the board, None: all of them. runs: those of the pipelines of the project
    (actions.pipeline_history.show), a tab more; None: no such tab."""
    full = history_rows(events, name is None, True) or ("nothing yet",)
    if project is None:
        body = full
    else:
        own = [event for event in events if event["project"] == project]
        body = [Section(project, history_rows(own, name is None, False) or ("nothing in this project yet",)),
                Section("Full history", full)]
        if runs is not None:
            body.append(Section("Pipelines", run_rows(runs, with_name=True)))
    more = [f"familiar board history{f' {name}' if name else ''} --last N"] if len(events) > HISTORY_SHOWN else []
    if len(runs or ()) > RUNS_SHOWN:
        more.append("familiar pipeline history --last N")
    return InfoScreen(f"history of board {name}" if name else "history", body,
                      end=(f"the last {HISTORY_SHOWN} are shown; more: {', '.join(more)}", "hint") if more else None,
                      tabs=True)


def presents_itself(data):
    """An unknown board the TUI can add: it gives its identifier over USB."""
    return not data["board"] and data["has_id"]


NO_ROLE = ".none"  # the id of the option "(no role)": a role name never has a dot
NEW_ROLE = ".new"  # the option "+ new role": a dialog defines it (RoleDefScreen), then it is given


def role_of(option):
    """The role of a chosen option: "" for no role, NEW_ROLE for a new one."""
    return "" if option.id == NO_ROLE else option.id


def role_options(roles):
    """The options of a choice of role: no role first, then the roles defined with what they mean, then a new one."""
    return ([Option("(no role)", id=NO_ROLE)]
            + [Option(Content(f"{name}: {meaning}" if meaning else name), id=name) for name, meaning in roles.items()]
            + [Option("+ new role", id=NEW_ROLE)])


class BoardScreen(InfoScreen):
    """The details of a board: dismissed with the id of the button (buttons: (id, label), e.g. "add", "role",
    "edit"), or None (Close, Esc). reveal: a function that gives the sections with the identifier (Show id, i), or
    None when there is none to show or it is shown already. history: a function that opens the history of the board
    over this window (History, h), or None for a board that has none."""

    BINDINGS = [("i", "show_id", "Show id"), ("h", "history", "History")]

    def __init__(self, title, sections, buttons=(), reveal=None, history=None):
        super().__init__(title, sections)
        self.buttons, self.reveal, self.history = list(buttons), reveal, history

    def button_rows(self):
        """What changes the board in a row of its own."""
        last = ([("show-id", "Show id")] if self.reveal else []) + (
            [("history", "History")] if self.history else []) + [("close", "Close")]
        return ([self.buttons] if self.buttons else []) + [last]

    async def pressed(self, button_id):
        if button_id == "show-id":
            await self.action_show_id()
        elif button_id == "history":
            self.action_history()
        else:
            self.dismiss(None if button_id == "close" else button_id)

    def action_history(self):
        if self.history:
            self.history()

    async def action_show_id(self):
        """The identifier in this window only: closed, it is hidden again."""
        if not self.reveal:
            return
        sections = self.reveal()
        if sections is None:  # it could not be read (e.g. the board went away): the app has said why
            return
        self.reveal = None
        await self.show(sections)
        self.query_one(VerticalScroll).scroll_end(animate=False)  # the identifier is at the end
        await self.query_one("#show-id").remove()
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


class RenameScreen(ModalScreen):
    """The name of a board in a field: dismissed with the text (Enter, Save), or None (Esc, Cancel)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    RenameScreen { align: center middle; }
    RenameScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                              background: $surface; }
    RenameScreen .title { text-style: bold; margin-bottom: 1; }
    RenameScreen Horizontal { height: auto; margin-top: 1; }
    RenameScreen Button { margin-right: 2; }
    """

    def __init__(self, name):
        super().__init__()
        self.board_name = name

    def compose(self):
        with Vertical():
            yield Static(f"a new name for board {self.board_name}: letters, digits, - and _; its roles in every "
                         "profile follow it", classes="title", markup=False)
            yield Input(self.board_name, placeholder="e.g. xiao-2")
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
    """The role of a board: dismissed with the role ("" for no role, NEW_ROLE for a new one), or None (Esc)."""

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
            yield OptionList(*role_options(self.roles))

    def on_mount(self):
        options = self.query_one(OptionList)
        keys = [""] + list(self.roles)
        options.highlighted = keys.index(self.current) if self.current in keys else 0
        options.focus()

    def on_option_list_option_selected(self, event):
        self.dismiss(role_of(event.option))


class ExtraRolesScreen(ModalScreen):
    """The extra roles of a board: dismissed with the list of them (Save; empty: none), or None (Esc, Cancel). The
    roles defined but its own one, to tick (there is one at least: the app sees to it)."""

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
            yield SelectionList(*((Content(f"{r}: {meaning}" if meaning else r), r, r in self.current)
                                  for r, meaning in self.roles.items()))
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(SelectionList).focus()

    def on_button_pressed(self, event):
        self.dismiss(list(self.query_one(SelectionList).selected) if event.button.id == "save" else None)


class RoleDefScreen(ModalScreen):
    """A role and what it means: dismissed with (name, what it means), or None (Esc, Cancel). name given: only what
    it means changes (the name is shown, not edited)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    RoleDefScreen { align: center middle; }
    RoleDefScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                               background: $surface; }
    RoleDefScreen .title { text-style: bold; margin-bottom: 1; }
    RoleDefScreen .label { margin-top: 1; }
    RoleDefScreen Horizontal { height: auto; margin-top: 1; }
    RoleDefScreen Button { margin-right: 2; }
    """

    def __init__(self, title, name=None, meaning=""):
        super().__init__()
        self.title_text, self.role_name, self.meaning = title, name, meaning

    def compose(self):
        with Vertical():
            yield Static(self.title_text, classes="title", markup=False)
            yield Static("name: letters, digits, - and _", markup=False)
            yield Input(self.role_name or "", placeholder="e.g. nexus", id="role-name",
                        disabled=self.role_name is not None)
            yield Static(f"what it means (optional, one line, at most {NOTE_MAX} characters):", classes="label",
                         markup=False)
            yield Input(self.meaning, max_length=NOTE_MAX, placeholder="e.g. the hub", id="role-help")
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one("#role-help" if self.role_name is not None else "#role-name", Input).focus()

    def _save(self):
        self.dismiss((self.query_one("#role-name", Input).value.strip(), self.query_one("#role-help", Input).value))

    def on_input_submitted(self, event):
        self._save()

    def on_button_pressed(self, event):
        if event.button.id == "save":
            self._save()
        else:
            self.dismiss(None)


class AddBoardScreen(ModalScreen):
    """A name and a role for an unknown board: dismissed with (name, role; "" for no role, NEW_ROLE for a new one),
    or None (Esc). Enter in the name, or a role chosen in the list, adds it."""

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
            yield OptionList(*role_options(self.roles))
            with Horizontal():
                yield Button("Add", id="add")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(OptionList).highlighted = 0
        self.query_one("#name", Input).focus()

    def _role(self):
        options = self.query_one(OptionList)
        return role_of(options.get_option_at_index(options.highlighted or 0))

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
