# SPDX-License-Identifier: Apache-2.0
"""The details of a board (actions.act_board.details) and the dialogs that add a board, link a USB device with it,
set its ports, its role and its extra roles, write its note, rename it, add a role or change what it means; and the
window of the history."""

from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content  # a text as it is: it may hold [ ]
from textual.widgets import Button, Input, OptionList, SelectionList, Static
from textual.widgets.option_list import Option

from ... import actions
from ...boards import catalog
from ...boards.inventory import NOTE_MAX
from ..info import InfoScreen, Row, Section, tilde
from ..panels import board_state, has_parts, missing_parts
from ..pipeline import RUNS_SHOWN, run_rows
from .common import Dialog

ID_KINDS = {"usb-serial": "the USB serial number: the board presents itself",
            "ask": "none over USB: familiar asks which board it is (familiar board identify reads it)"}


def board_sections(data):
    """The details of a board, as actions.act_board.details gives them, for an InfoScreen."""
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
    several = data["ports"] if has_parts(data) else []
    ports = [Row(f"port {p['interface']}", p["port"] + (f"  {p['name']}" if p["name"] else ""),
                 "; ".join(text for text in ("the monitor opens it" if p["monitor"] else "",
                                             f"in use by {', '.join(p['in_use'])}" if p["in_use"] else "") if text)
                 or None)
             for p in several] or [
                 Row("port", data["port"] if data["ports"] or not data["port"] else "none: no serial port, no monitor")]
    missing = [Row(name, "not connected") for name in missing_parts(data)] if data["port"] else []
    ids = [Row("identified", ID_KINDS.get(data["id_kind"]))]
    if data["id_hint"]:
        ids.append(Row("read the id", data["id_hint"]))
    sections = [
        Section("BOARD", (Row("board", name), Row("type", data["type"] or None, data["type_help"] or None),
                          Row("role", data["role"] or None),
                          Row("extra roles", ", ".join(data["extra_roles"]) or None),
                          Row("note", data["note"] or None),
                          *((Row("tools", ", ".join(data["tools"]) or "none: any command fits it"),)
                            if data["board"] else ()))),
        Section("CONNECTION", (Row("state", board_state(data)), *ports, *missing,
                               Row("maker", data["manufacturer"] or None), Row("USB", data["usb"] or None))),
    ]
    if data["board"]:
        run, used, shown = data["last_run"], data["last_used"], actions.act_history.time_text
        sections.append(Section("HISTORY", (
            Row("last run", f"{actions.act_history.run_text(run)}, {shown(run['time'])}" if run else None),
            Row("last used", shown(used) if used else None))))
    sections.append(Section("IDENTIFIER", (*ids, Row("id", identifier))))
    if not data["board"]:
        how = ["Add board (a) puts it in your collection, with a role; then it can have a note."
               + ("" if data["has_id"] else " It does not present itself: you give its identifier.")
               if data["types"] else f"No board type has its USB IDs: write one in {tilde(catalog.types_path())}."]
        if data["ports"]:
            how.append("If it is the second cable of a board you have, or an adapter on its pins: Link with a board.")
        sections.append(Section("TO ADD IT", tuple(how)))
    return sections


HISTORY_SHOWN = 100  # events in a tab of the history; the command line shows as many as it is asked for
_COLOURS = {"ok": "ok", "failed": "problem", "disconnected": "problem"}


def history_rows(events, with_board, with_project):
    """Events (actions.act_history.show) as rows: the time, what was done and how it ended, where."""
    rows = []
    for event in events[:HISTORY_SHOWN]:
        what = actions.act_history.what(event) + (f": {event['result']}" if event["result"] else "")
        rows.append(Row(actions.act_history.time_text(event["time"]),
                        f"{event['board']}  {what}" if with_board else what,
                        actions.act_history.where(event, with_project), _COLOURS.get(event["result"])))
    return tuple(rows)


def history_parts(events, project, name=None, runs=None):
    """The history: (title, body, end): what was done with the boards in the project of now, then everything, in a
    tab each; without a project only everything. name: the board, None: all of them. runs: those of the pipelines of
    the project (actions.act_pipeline_history.show), a tab more; None: no such tab."""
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
    return (f"history of board {name}" if name else "history", body,
            (f"the last {HISTORY_SHOWN} are shown; more: {', '.join(more)}", "hint") if more else None)


def history_screen(events, project, name=None, runs=None):
    """The window of the history (history_parts), with the box always open in a new tab."""
    title, body, end = history_parts(events, project, name, runs)
    return InfoScreen(title, body, end=end, tabs=True, view="history")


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
        """What changes the board in a row of its own; Tools, Ports and New command open another window, and the row
        has no place for them."""
        windows = [button for button in self.buttons if button[0] in ("tools", "ports", "command")]
        first = [button for button in self.buttons if button not in windows]
        last = ([("show-id", "Show id")] if self.reveal else []) + (
            [("history", "History")] if self.history else []) + windows + [("close", "Close")]
        return ([first] if first else []) + [last]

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


class NoteScreen(Dialog):
    """The note of a board in a field: dismissed with the text (Enter, Save; empty: no note), or None (Esc)."""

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


def tool_list(text):
    """The tools written in a field, e.g. "west jlink" or "west, jlink": ["west", "jlink"]."""
    return text.replace(",", " ").split()


class ToolsScreen(Dialog):
    """The tools of a board in a field, by spaces: dismissed with the text (Enter, Save; empty: none, any command fits
    it), or None (Esc)."""

    def __init__(self, name, tools):
        super().__init__()
        self.board_name, self.tools = name, tools

    def compose(self):
        with Vertical():
            yield Static(f"tools of board {self.board_name}: what it is flashed and debugged with, by spaces; a "
                         "command with tools fits it only when it has them all; empty: any command fits it",
                         classes="title", markup=False)
            yield Input(" ".join(self.tools), placeholder="e.g. west jlink")
            with Horizontal():
                yield Button("Save", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self.dismiss(event.value)

    def on_button_pressed(self, event):
        self.dismiss(self.query_one(Input).value if event.button.id == "save" else None)


class RenameScreen(Dialog):
    """The name of a board in a field: dismissed with the text (Enter, Save), or None (Esc, Cancel)."""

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


class RoleScreen(Dialog):
    """The role of a board: dismissed with the role ("" for no role, NEW_ROLE for a new one), or None (Esc)."""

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


class ExtraRolesScreen(Dialog):
    """The extra roles of a board: dismissed with the list of them (Save; empty: none), or None (Esc, Cancel). The
    roles defined but its own one, to tick (there is one at least: the app sees to it)."""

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


class RoleDefScreen(Dialog):
    """A role and what it means: dismissed with (name, what it means), or None (Esc, Cancel). name given: only what
    it means changes (the name is shown, not edited)."""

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


class AddBoardScreen(Dialog):
    """An unknown board: its name and role, its type when several fit, and its identifier when it may not present
    itself. Dismissed with (what, fields), or None (Esc, Cancel). what: "add" (Add, Enter in the last field, a role
    chosen in the list) or "read" (Read id); fields: name, role ("" for no role, NEW_ROLE for a new one), type, id (""
    for none given), tools (a list, maybe empty). types: the rows of actions.act_board.type_rows that fit it;
    has_serial: it has a USB serial number; values: the fields of the last time; said: the lines the program of Read
    id wrote."""

    DEFAULT_CSS = """
    AddBoardScreen > Vertical { max-height: 100%; overflow-y: auto; }
    AddBoardScreen VerticalScroll { height: auto; max-height: 8; }
    """

    def __init__(self, port, roles, types, has_serial=True, values=None, said=()):
        super().__init__()
        self.port, self.roles, self.types, self.said = port, roles, types, list(said)
        self.values = values or {"name": "", "role": "", "type": types[0]["name"], "id": "", "tools": []}
        self.asks_id = not has_serial or any(t["id"] == "ask" for t in types)
        self.id_may_be_empty = has_serial and any(t["id"] == "usb-serial" for t in types)

    def compose(self):
        with Vertical():
            yield Static(f"add the board on {self.port} to your collection", classes="title", markup=False)
            yield Static("name: letters, digits, - and _; it goes to the logs, so not its MAC", markup=False)
            yield Input(self.values["name"], placeholder="e.g. xiao-2", id="name")
            if len(self.types) > 1:
                yield Static("its type (several fit its USB IDs):", classes="label", markup=False)
                yield OptionList(*(Option(Content(f"{t['name']}: {t['help']}" if t["help"] else t["name"]))
                                   for t in self.types), id="types")
            if self.asks_id:
                empty = "; empty: its USB serial number" if self.id_may_be_empty else ""
                yield Static(f"its identifier, e.g. its MAC{empty}; it never goes to the logs:", classes="label",
                             markup=False)
                yield Input(self.values["id"], id="board-id")
                for hint in dict.fromkeys(t["id_hint"] for t in self.types if t["id_hint"]):
                    yield Static(f"by hand: {hint.replace('{port}', self.port)}", classes="hint", markup=False)
                if self.said:
                    yield Static("Read id gave:", classes="label", markup=False)
                    yield VerticalScroll(Static("\n".join(self.said), markup=False))
            yield Static("role in this profile:", classes="label", markup=False)
            yield OptionList(*role_options(self.roles), id="roles")
            yield Static("tools it is flashed and debugged with, by spaces (may be left empty):", classes="label",
                         markup=False)
            yield Input(" ".join(self.values.get("tools", [])), placeholder="e.g. west jlink", id="tools")
            with Horizontal():
                yield Button("Add", id="add")
                if self.asks_id and any(t["read_id"] for t in self.types):
                    yield Button("Read id", id="read")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        options = [""] + list(self.roles)
        role = self.values["role"]
        self.query_one("#roles", OptionList).highlighted = (
            len(options) if role == NEW_ROLE else options.index(role) if role in options else 0)
        for types in self.query("#types"):
            names = [t["name"] for t in self.types]
            types.highlighted = names.index(self.values["type"])
        self.query_one("#board-id" if self.said else "#name", Input).focus()

    def _highlighted(self, name):
        return self.query_one(name, OptionList).highlighted or 0

    def _done(self, what):
        role = self.query_one("#roles", OptionList).get_option_at_index(self._highlighted("#roles"))
        fields = {"name": self.query_one("#name", Input).value.strip(), "role": role_of(role),
                  "type": self.types[self._highlighted("#types") if len(self.types) > 1 else 0]["name"],
                  "id": self.query_one("#board-id", Input).value.strip() if self.asks_id else "",
                  "tools": tool_list(self.query_one("#tools", Input).value)}
        self.dismiss((what, fields))

    def on_input_submitted(self, event):
        if event.input.id == "name" and (self.asks_id or len(self.types) > 1):
            self.focus_next()
        else:
            self._done("add")

    def on_option_list_option_selected(self, event):
        if event.option_list.id == "types":
            self.focus_next()
        else:
            self._done("add")

    def on_button_pressed(self, event):
        if event.button.id == "cancel":
            self.dismiss(None)
        else:
            self._done(event.button.id)


class LinkScreen(Dialog):
    """A board of the collection for a USB device, and the name of the link: dismissed with (board, name) (Enter in the
    name, Link), or None (Esc, Cancel). There is one board at least: the app sees to it."""

    def __init__(self, port, names):
        super().__init__()
        self.port, self.names = port, names

    def compose(self):
        with Vertical():
            yield Static(f"link the device on {self.port} with a board: its ports become ports of the board",
                         classes="title", markup=False)
            yield Static("the board:", markup=False)
            yield OptionList(*self.names, markup=False)
            yield Static("the name of the link: letters, digits, - and _; a name the board has already: the same "
                         "device, when another program makes it present itself in another way", classes="label",
                         markup=False)
            yield Input(placeholder="e.g. usb, or uart for an adapter")
            with Horizontal():
                yield Button("Link", id="link")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        options = self.query_one(OptionList)
        options.highlighted = 0
        options.focus()

    def _done(self):
        self.dismiss((self.names[self.query_one(OptionList).highlighted or 0], self.query_one(Input).value.strip()))

    def on_option_list_option_selected(self, event):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self._done()

    def on_button_pressed(self, event):
        if event.button.id == "link":
            self._done()
        else:
            self.dismiss(None)


class PortScreen(Dialog):
    """One port of a board (a row of the ports of actions.act_board.list_all): dismissed with ("name", the text) (Enter,
    Save name), ("monitor", None), ("clear", None), or None (Esc, Cancel)."""

    DEFAULT_CSS = """
    PortScreen Button { min-width: 0; }
    """

    def __init__(self, name, port):
        super().__init__()
        self.board_name, self.port = name, port

    def compose(self):
        monitor = "; the monitor opens it" if self.port["monitor"] else ""
        with Vertical():
            yield Static(f"port {self.port['interface']} of board {self.board_name}, now {self.port['port']}{monitor}",
                         classes="title", markup=False)
            yield Static("your name for it: letters, digits, - and _", markup=False)
            yield Input(self.port["name"] or "", placeholder="e.g. logs")
            yield Static("Clear takes its name away, and the choice for the monitor", classes="hint", markup=False)
            with Horizontal():
                yield Button("Save name", id="name")
                yield Button("Use for the monitor", id="monitor")
                yield Button("Clear", id="clear")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self.dismiss(("name", event.value.strip()))

    def on_button_pressed(self, event):
        if event.button.id == "cancel":
            self.dismiss(None)
        elif event.button.id == "name":
            self.dismiss(("name", self.query_one(Input).value.strip()))
        else:
            self.dismiss((event.button.id, None))


def part_options(data):
    """What Ports of the details of a board lists: [(text, its port or None, the name of the linked device or None)]."""
    found = [(f"port {p['interface']}: {p['port']}" + (f" {p['name']}" if p["name"] else "")
              + (" (monitor)" if p["monitor"] else ""), p, None) for p in data["ports"] if p["interface"]]
    return found + [(f"unlink {link['name']}" + ("" if link["connected"] else " (not connected)"), None, link["name"])
                    for link in data["links"]]
