# SPDX-License-Identifier: Apache-2.0
"""The panels of the TUI: a table with a title, and a note under it when there is something to say instead."""

from textual.binding import Binding
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import DataTable, Static

from .. import actions


NOTE_SHOWN = 20  # characters of a note in the Boards panel; the whole note is in the details


class Table(DataTable):
    """A table of a panel: Enter or a double click opens the highlighted row (Panel.Opened)."""

    BINDINGS = [Binding("enter", "open", "Details", show=False)]

    def action_open(self):
        self.parent.opened()

    def on_click(self, event):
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
        self.shown = []  # the rows (key, cells) in the table now

    def compose(self):
        yield Table(cursor_type="row")
        yield Static(classes="note", markup=False)

    def current(self):
        """The key of the highlighted row, or None."""
        table = self.query_one(DataTable)
        if not table.row_count:
            return None
        return table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value

    def opened(self):
        key = self.current()
        if key is not None:
            self.post_message(self.Opened(self, key))

    def rows(self):
        table = self.query_one(DataTable)
        return [[str(cell) for cell in table.get_row_at(i)] for i in range(table.row_count)]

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
        for key, cells in rows:
            table.add_row(*cells, key=key)
            keys.append(key)
        if before in keys:
            table.move_cursor(row=keys.index(before))
        self.shown, self.note = rows, note
        widget = self.query_one(".note", Static)
        widget.update(note)
        widget.display = bool(note)


def board_state(row):
    if row["port"] is None:
        return "not connected"
    return f"busy ({', '.join(row['in_use'])})" if row["in_use"] else "connected"


def board_rows(rows):
    """The rows of familiar board list --all: (board, type, role, state, port, note); a key for each."""
    found = []
    for r in rows:
        if r["board"]:
            name = r["board"]
        elif r["candidates"]:
            name = f"one of {', '.join(r['candidates'])}"
        else:
            name = "unknown"
        board_type = r["type"] or " or ".join(r["types"]) or "-"
        note = r["note"] or ""
        if len(note) > NOTE_SHOWN:
            note = note[:NOTE_SHOWN - 1] + "…"
        found.append((r["board"] or r["port"],
                      (name, board_type, r["role"] or "-", board_state(r), r["port"] or "-", note)))
    return found


def variant_rows(command, kind, rows):
    """(rows, note) of familiar run COMMAND --list: (variant, state, help); kind as actions.run.variants gives it."""
    if kind == "none":
        return [], f"command '{command.name}' takes no variant"
    if kind == "built":
        state = {r["name"]: f"built {r['built']}  {actions.output.mib(r['size'])}" if r["built"] else "-"
                 for r in rows}
    elif kind == "ready":
        state = {r["name"]: f"made {r['made']}" for r in rows}
    else:
        state = {r["name"]: "" for r in rows}
    note = f"nothing ready for '{command.name}': it needs {command.needs}" if kind == "ready" and not rows else ""
    return [(r["name"], (r["name"], state[r["name"]], r["help"] or "")) for r in rows], note
