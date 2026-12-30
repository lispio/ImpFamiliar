# SPDX-License-Identifier: Apache-2.0
"""The panels of the TUI: a table with a title, and a note under it when there is something to say instead.

A table may have sections (the Boards panel; the Commands panel when the commands have a group; the Scripts panel):
a heading row over the rows of each. The cursor never stays on a heading: Up and Down go over it, and a heading is
never "the highlighted row".

In the Boards panel a board with several ports, or with linked devices, opens into a row for each (BoardsPanel).
"""

from rich.text import Text
from textual.binding import Binding
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import DataTable, Static

from .. import actions
from ..project import fill
from ..boards.usb import NO_PORT
from .info import Row, Section


NOTE_SHOWN = 20  # characters of a note in the Boards panel; the whole note is in the details
SECTION = "§"  # the key of a heading row starts with it (a board name or a port never does)
PART = "|"  # the key of a row of a part of a board: the key of the board, PART, the number of the port (no name has it)
SECTIONS = ("connected", "busy", "unknown", "not connected")  # of the Boards panel, in this order


def is_section(key):
    return key is not None and key.startswith(SECTION)


def is_port(key):
    """The key of a row of the Boards panel is the port of an unknown board (or its USB place, for one without a port),
    not a name: a name has no / and no :."""
    return key is not None and key.startswith(("/", NO_PORT))


def board_key(key):
    """The key of the board a row of the Boards panel is of: its own row, or the one of its part."""
    return key and key.partition(PART)[0]


class Table(DataTable):
    """A table of a panel: Enter or a double click opens the highlighted row (Panel.Opened)."""

    BINDINGS = [Binding("enter", "open", "Details", show=False)]

    def action_open(self):
        self.parent.opened()

    def action_cursor_right(self):
        if not self.parent.fold(True):
            super().action_cursor_right()

    def action_cursor_left(self):
        if self.scroll_x > 0 or not self.parent.fold(False):  # what was scrolled to the right goes back first
            super().action_cursor_left()

    def on_click(self, event):
        row = event.style.meta.get("row", -1)
        if event.x + self.scroll_x <= 2 and self.parent.fold(None, row):  # on the arrow, or the spaces around it
            return
        if getattr(event, "chain", 1) == 2:  # the first click has highlighted the row
            self.parent.opened()


class Panel(Vertical):
    """A titled table of rows (key, cells); the note says why it is empty, or what went wrong."""

    DEFAULT_CSS = """
    Panel { border: round $primary; height: 1fr; }
    Panel:focus-within { border: round $accent; }
    Panel DataTable { height: auto; max-height: 100%; }
    Panel .note { color: $text-muted; padding: 0 1; display: none; }
    """

    class Opened(Message):
        """A row of the panel is opened: Enter, or a double click."""

        def __init__(self, panel, key):
            super().__init__()
            self.panel, self.key = panel, key

    def __init__(self, title, columns, id):
        super().__init__(id=id)
        self.border_title, self.columns = title, columns
        self.note = ""
        self.shown = []  # the rows (key, cells) in the table now, headings too
        self.last_row = 0  # the row the cursor was on: which way it goes over a heading

    def compose(self):
        yield Table(cursor_type="row")
        yield Static(classes="note", markup=False)

    def current(self):
        """The key of the highlighted row, or None (also on a heading)."""
        table = self.query_one(DataTable)
        if not table.row_count:
            return None
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        return None if is_section(key) else key

    def on_data_table_row_highlighted(self, event):
        """The cursor goes over a heading, the way it moves; the app is not told about a heading. An event that
        comes late (the cursor has moved since, e.g. the table was filled again) is old news: it changes nothing."""
        row = event.cursor_row
        if row != event.data_table.cursor_row or row >= len(self.shown):
            event.stop()
            return
        key = self.shown[row][0]  # the row there now, not the one of the event: the table may be new
        if not is_section(key):
            self.last_row = row
            return
        event.stop()
        table = event.data_table
        step = 1 if row >= self.last_row else -1
        for target in (row + step, row - step):
            if 0 <= target < table.row_count and not is_section(self.shown[target][0]):
                table.move_cursor(row=target)
                return

    def choose(self, key):
        """Highlight the row key, if it is there."""
        keys = [shown for shown, _ in self.shown]
        if key in keys:
            self.query_one(DataTable).move_cursor(row=keys.index(key))

    def fold(self, opened, row=None):
        """Open (True), close (False) or turn (None) the highlighted row, or the one given; False: there is nothing to
        open or close here."""
        return False

    def opened(self):
        key = self.current()
        if key is not None:
            self.post_message(self.Opened(self, key))

    def rows(self):
        """The rows in the table as text, without the headings (for the tests)."""
        table = self.query_one(DataTable)
        return [[str(cell) for cell in table.get_row_at(i)] for i in range(table.row_count)
                if not is_section(self.shown[i][0])]

    def headings(self):
        """The headings in the table, as text, in their order (for the tests)."""
        return [cells[0] for key, cells in self.shown if is_section(key)]

    def show(self, rows, note=""):
        """Put rows in the table; the row highlighted before stays highlighted if it is still there. The same rows
        again change nothing: no flicker, the scroll stays."""
        table = self.query_one(DataTable)
        if not table.columns:
            table.add_columns(*self.columns)
        rows = [(key, tuple(cells)) for key, cells in rows]
        if rows == self.shown and note == self.note:
            return
        before = self.current()
        table.clear()
        keys = []
        for key, cells in rows:  # Text: a note or a help may hold [ ]; a cell already Text has its style (greyed)
            table.add_row(*(cell if isinstance(cell, Text) else Text(cell) for cell in cells), key=key)
            keys.append(key)
        if before in keys:
            table.move_cursor(row=keys.index(before))
        elif keys:  # the first row that is not a heading
            table.move_cursor(row=next((i for i, key in enumerate(keys) if not is_section(key)), 0))
        self.last_row = table.cursor_row
        self.shown, self.note = rows, note
        widget = self.query_one(".note", Static)
        widget.update(note)
        widget.display = bool(note)


GREYED = "dim"  # the style of a row that does not fit: shown with why, never hidden


def greyed(cells, why):
    """The cells of a row; when why says it does not fit: greyed, with why at the end of the last one (the help)."""
    if not why:
        return tuple(cells)
    *first, last = cells
    return tuple(Text(cell, style=GREYED) for cell in (*first, " ".join(p for p in (last, f"({why})") if p)))


def command_rows(rows, unfit=lambda name: ""):
    """The rows of familiar run: (command, help), a key for each; under the heading of their group, e.g.
    "── build (2) ──", when the commands have a group. unfit(name): why the command does not fit the highlighted
    board, "" when it does: then its row is greyed."""
    found = []
    for group, entries in actions.act_run.grouped(rows):
        if group is not None:
            found.append((SECTION + group, (f"── {group} ({len(entries)}) ──", "")))
        found.extend((r["name"], greyed((r["name"], r["help"] or ""), unfit(r["name"]))) for r in entries)
    return found


PATH_FROM = {"default": "the default", "project": "[paths] of the project", "profile": "[paths] of the profile",
             "--path": "--path of this run"}


def command_sections(data, unfit=""):
    """The details of a command (actions.act_run.command), for an InfoScreen: what it is, what it runs as written in the
    file, and where the paths it uses are (the scripts, the builds), with the place that gives them. unfit: why it
    does not fit the highlighted board, or ""."""
    tools = ", ".join(data["tools"]) or "none: any board"
    sections = [
        Section("COMMAND", (
            Row("help", data["help"] or None),
            Row("group", data["group"] or None),
            Row("variant", f"one of the set '{data['variant']}' (the highlighted one)" if data["variant"] else "none"),
            Row("board", "the highlighted one (it asks first)" if data["board"] else "none"),
            *((Row("tools", tools, unfit or None, "warning" if unfit else None),) if data["board"] else ()),
            Row("arguments", "after -- (R: run with options)" if data["args"] else "none"))),
        Section("RUNS (as written in the file)", tuple(data["steps"])),
    ]
    if data["paths"]:
        sections.append(Section("THE PATHS IT USES", tuple(
            Row(p["name"], p["path"], f"from {PATH_FROM[p['from']]}" + ("" if p["exists"] else "; no such folder yet"))
            for p in data["paths"])))
    return sections


def has_parts(row):
    """Whether a connected board has a row for each of its ports: it has several, or linked devices."""
    return row["port"] is not None and (len(row["ports"]) > 1 or bool(row["links"]))


def missing_parts(row):
    """The USB devices of a connected board that are not there now: "main device", the names of the linked ones."""
    return ([] if row["main_connected"] else ["main device"]) + [
        link["name"] for link in row["links"] if not link["connected"]]


def board_state(row):
    if row["port"] is None:
        return "not connected"
    return f"busy ({', '.join(row['in_use'])})" if row["in_use"] else "connected"


def board_section(row):
    if row["port"] is None:
        return "not connected"
    if not row["board"]:
        return "unknown"
    return "busy" if row["in_use"] else "connected"


def role_text(row):
    """The Role column: "node +nexus" (the role, then the extra ones), "-" without a role."""
    if not row["role"]:
        return "-"
    return row["role"] + "".join(f" +{r}" for r in row.get("extra_roles", []))


def short_port(device):
    """"ttyACM0": without /dev/, which is the same for every port; the details have the whole name."""
    return device.removeprefix("/dev/")


def port_text(row):
    """The Port column: the port, and what uses the board now, e.g. "ttyACM0  picocom"; what uses another port of it has
    the number of that port: "ttyACM0  04: picocom". "-" when not connected."""
    if row["port"] is None:
        return "-"
    if not row["ports"]:
        return "  ".join(["no port"] + ([", ".join(row["in_use"])] if row["in_use"] else []))
    users = [("" if p["port"] == row["port"] else f"{p['interface'] or short_port(p['port'])}: ")
             + ", ".join(p["in_use"]) for p in row["ports"] if p["in_use"]]
    return "  ".join([short_port(row["port"])] + ([", ".join(users)] if users else []))


def last_run(row):
    """"flash blinky (failed), 12-11 14:02": the last command run on the board, in any project; "" for none."""
    run = row["last_run"]
    return f"{actions.act_history.run_text(run)}, {actions.act_history.short_time_text(run['time'])}" if run else ""


def _count(row):
    """After the name of a board: " (2)", its ports; " (1/2)", its USB devices, when some of them are not there."""
    missing = len(missing_parts(row)) if row["port"] is not None else 0
    if missing:
        total = 1 + len(row["links"])
        return f" ({total - missing}/{total})"
    return f" ({len(row['ports'])})" if len(row["ports"]) > 1 else ""


def _part_rows(key, row):
    """The rows of the parts of a board: its ports, then its USB devices that are not there."""
    found = []
    for port in row["ports"]:
        number = port["interface"] or short_port(port["port"])
        text = short_port(port["port"]) + (" (monitor)" if port["monitor"] else "")
        if port["in_use"]:
            text += f"  {', '.join(port['in_use'])}"
        name = f" {port['name']}" if port["name"] else ""
        found.append((f"{key}{PART}{number}", (f"    {number}{name}", "", text, "", "", "")))
    return found + [(f"{key}{PART}{name}", (f"    {name}", "", "not connected", "", "", ""))
                    for name in missing_parts(row)]


def board_rows(rows, opened=()):
    """The rows of familiar board list --all: (board, role, port, last run, note, type), a key for each, in sections
    (SECTIONS), each under its heading, e.g. "── busy (1) ──"; a section without boards is not shown. A board with
    several ports, or with linked devices, has an arrow; under one of opened (keys) there is a row for each part."""
    sections = {name: [] for name in SECTIONS}
    arrows = any(has_parts(r) for r in rows)  # none: no place is left for them
    for r in rows:
        key = r["board"] or r["port"]
        if r["board"]:
            name = r["board"]
        elif r["candidates"]:
            name = f"one of {', '.join(r['candidates'])}"
        else:
            name = "unknown"
        is_open = has_parts(r) and key in opened
        if arrows:
            name = ("▾ " if is_open else "▸ " if has_parts(r) else "  ") + name
        board_type = r["type"] or " or ".join(r["types"]) or "-"
        note = r["note"] or ""
        if len(note) > NOTE_SHOWN:
            note = note[:NOTE_SHOWN - 1] + "…"
        cells = (name + _count(r), role_text(r), port_text(r), last_run(r), note, board_type)
        sections[board_section(r)].append([(key, cells)] + (_part_rows(key, r) if is_open else []))
    found = []
    for name, entries in sections.items():
        if entries:
            found.append((SECTION + name, (f"── {name} ({len(entries)}) ──", "", "", "", "", "")))
            for entry in entries:
                found.extend(entry)
    return found


class EntriesPanel(Panel):
    """The panel Commands or Pipelines: e changes the highlighted one, Delete takes it out of its file (elsewhere
    Delete is of the boards)."""

    BINDINGS = [Binding("e", "app.edit_entry", "Edit", show=False),
                Binding("delete", "app.remove_entry", "Remove", show=False)]


class BoardsPanel(Panel):
    """The Boards panel: which boards are open stays until the TUI ends, also while they are not connected."""

    def __init__(self, id):
        super().__init__("Boards", ("Board", "Role", "Port", "Last run", "Note", "Type"), id)
        self.read = []  # the rows of actions.act_board.list_all shown now
        self.opened_boards = set()  # their keys

    def show_boards(self, rows, note=""):
        """Put the boards in the table. When the row of a part is there no more, the cursor goes to its board."""
        before = self.current()
        self.read = rows
        self.show(board_rows(rows, self.opened_boards), note)
        if before is not None and self.current() != before:
            self.choose(board_key(before))

    def board(self):
        """The key of the highlighted board, also when the row of its part is highlighted; or None."""
        return board_key(self.current())

    def part(self):
        """(whether the row of a part is highlighted, its port as in the ports of actions.act_board.list_all, or None
        when this part is not connected)."""
        current = self.current()
        if current is None or PART not in current:
            return False, None
        key, _, number = current.partition(PART)
        row = next(r for r in self.read if (r["board"] or r["port"]) == key)
        return True, next((p for p in row["ports"] if (p["interface"] or short_port(p["port"])) == number), None)

    def renamed(self, old, new):
        if old in self.opened_boards:
            self.opened_boards.remove(old)
            self.opened_boards.add(new)

    def fold(self, opened, row=None):
        if row is None:
            key = self.board()
        else:
            shown = self.shown[row][0] if 0 <= row < len(self.shown) else None
            key = None if shown is None or PART in shown else shown
        if not any((r["board"] or r["port"]) == key and has_parts(r) for r in self.read):
            return False
        is_open = key in self.opened_boards
        if opened is is_open:
            return False
        if is_open:
            self.opened_boards.remove(key)
        else:
            self.opened_boards.add(key)
        self.show_boards(self.read, self.note)
        return True


LAST_USED = 5  # how many scripts the section "last used" shows
LAST = "*"  # the key of a row there starts with it: the same script has its own row in the section of its folder


def script_path(key):
    """The file of the script of a row of the panel Scripts (None: no row)."""
    return key and key.removeprefix(LAST)


def script_rows(folders, recent):
    """The rows of the panel Scripts: (script, help), a key for each (the file). folders: [(title, rows, or None
    when there is no such folder)]; recent: the files run last. First the ones used last, then a section for each
    folder, under its name; one folder and nothing used yet: no headings. Folders with nothing to show come last."""
    by_path = {r["path"]: r for _, rows in folders for r in rows or ()}
    last = [by_path[path] for path in recent if path in by_path][:LAST_USED]
    found = []
    if last:
        several = len(folders) > 1
        found.append((SECTION + LAST, (f"── last used ({len(last)}) ──", "")))
        found.extend((LAST + r["path"], (f"{r['folder']}/{r['name']}" if several else r["name"], r["help"]))
                     for r in last)
    for title, rows in sorted(folders, key=lambda folder: not folder[1]):
        if last or len(folders) > 1:
            count = "no such folder" if rows is None else len(rows)
            found.append((f"{SECTION}/{title}", (f"── {title} ({count}) ──", "")))
        found.extend((r["path"], (r["name"], r["help"])) for r in rows or ())
    return found


def script_details(row, planned):
    """The details of a script: what it does, its file, what runs and where (actions.act_script.plan, no arguments)."""
    return [Row("help", row["help"] or None), Row("file", row["path"]), Row("runs", fill.show(planned.step)),
            Row("in", planned.cwd)]


def variant_rows(command, kind, rows):
    """(rows, note) of familiar run COMMAND --list: (variant, state, help); kind as actions.act_run.variants gives
    it."""
    if kind == "none":
        return [], f"command '{command.name}' takes no variant"
    if kind == "built":
        state = {r["name"]: f"built {r['built']}  {actions.act_output.mib(r['size'])}" if r["built"] else "-"
                 for r in rows}
    elif kind == "ready":
        state = {r["name"]: f"made {r['made']}" for r in rows}
    else:
        state = {r["name"]: "" for r in rows}
    note = f"nothing ready for '{command.name}': it needs {command.needs}" if kind == "ready" and not rows else ""
    return [(r["name"], greyed((r["name"], state[r["name"]], r["help"] or ""),
                               "" if r["fits"] else actions.act_run.not_with(command, r["programmer"])))
            for r in rows], note
