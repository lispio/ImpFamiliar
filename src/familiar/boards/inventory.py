# SPDX-License-Identifier: Apache-2.0
"""The user's collection of boards (boards.toml): the boards with their linked devices, read and written; the checks of
the names and the notes."""

import re
from dataclasses import dataclass, field

from ..common import paths
from ..common.errors import UsageError
from ..config import reading
from ..config.schema import FORMAT_TEXT, NAME
from ..config.validate import fail, known, named, tool_names
from ..config.writing import toml_string
from .catalog import HEX4, PORT_NUMBER, interface_of

BOARDS_FILE = "boards.toml"
_BOARD_KEYS = ("name", "type", "id", "note", "tools", "monitor_port", "port_names", "links")  # from note on: optional
NOTE_MAX = 200  # characters of a note of a board
# A name that looks like an identifier: a MAC address, or a long hexadecimal number (a serial number).
_LOOKS_LIKE_ID = re.compile(r"([0-9A-Fa-f]{2}[:-]?){5}[0-9A-Fa-f]{2}|[0-9A-Fa-f]{8,}")


@dataclass(frozen=True)
class Link:
    """Another USB device of a board, as it presents itself."""

    name: str  # the user's name for it, e.g. "usb"
    vid: str  # lowercase hex
    pid: str
    id: str = ""  # its USB serial number; "": it has none, so any device with these USB IDs fits

    @property
    def identity(self):
        return self.vid, self.pid, self.id.casefold()


@dataclass(frozen=True)
class Board:
    name: str
    type: str
    id: str
    note: str = ""  # the user's short note, "" without one
    monitor_port: str = ""  # as in BoardType; goes before it
    port_names: dict = field(default_factory=dict)  # {the number of a port: the user's name for it}
    links: tuple = ()  # Links, several with one name: the same device as different programs show it
    tools: tuple = ()  # the names of the tools it is flashed and debugged with, e.g. ("west", "jlink"); (): not said

    @property
    def link_names(self):
        return list(dict.fromkeys(link.name for link in self.links))


def check_note(note):
    """Why a text cannot be the note of a board, or None: one line, at most NOTE_MAX characters. The answer never holds
    the note."""
    if any(ord(c) < 32 or ord(c) == 127 for c in note):  # new lines, tabs, escapes: they would break the file
        return "a note is one line of text, without control characters (tabs, new lines)"
    if len(note) > NOTE_MAX:
        return f"a note has at most {NOTE_MAX} characters (this one: {len(note)})"
    return None


def check_name(name, what="board"):
    if not NAME.fullmatch(name):
        raise UsageError(f"invalid {what} name '{name}': use only letters, digits, - and _")


def check_port_name(name):
    """Why a text cannot be the name of a port, or None."""
    if not NAME.fullmatch(name):
        return f"invalid port name '{name}': use only letters, digits, - and _"
    if interface_of(name):
        return f"invalid port name '{name}': it looks like the number of a port"
    return None


def looks_like_id(name, board_id=None):
    """Whether a name may be an identifier: names go to the log, identifiers do not."""
    return bool(_LOOKS_LIKE_ID.search(name)) or (board_id is not None and name.casefold() == board_id.casefold())


def _parse_links(path, where, entries, seen):
    """The Links of one board; seen: the identities of all the links so far, the same one twice is an error."""
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        fail(path, where, "links must be a list of entries: { name, vid, pid, id }")
    links = []
    for entry in entries:
        known(path, where, entry, ("name", "vid", "pid", "id"))
        if not all(isinstance(value, str) for value in entry.values()):
            fail(path, where, "links: every value is a string")
        if not NAME.fullmatch(entry.get("name", "")):
            fail(path, where, "links: name is required: letters, digits, - and _")
        if not all(HEX4.fullmatch(entry.get(key, "")) for key in ("vid", "pid")):
            fail(path, where, "links: vid and pid are required: 4 hex digits each")
        link = Link(entry["name"], entry["vid"].lower(), entry["pid"].lower(), entry.get("id", ""))
        if link.identity in seen:
            fail(path, where, f"links: the device of '{link.name}' is linked twice")
        seen.add(link.identity)
        links.append(link)
    return tuple(links)


def boards_path():
    return paths.config_dir() / BOARDS_FILE


def load():
    """The collection: {name: Board}."""
    path = boards_path()
    if not path.is_file():
        return {}
    collection, ids, linked = {}, set(), set()
    for name, where, entry in named(path, "boards", reading.load(path, "boards").get("boards", []), "board"):
        known(path, where, entry, _BOARD_KEYS)
        for key in ("type", "id"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                fail(path, where, f"{key} is required (a string)")
        note = entry.get("note", "")
        if not isinstance(note, str):
            fail(path, where, "note must be a string")
        if check_note(note):
            fail(path, where, check_note(note))
        if entry["id"].casefold() in ids:
            fail(path, where, "its id is used by another board too")
        ids.add(entry["id"].casefold())
        monitor, names = entry.get("monitor_port", ""), entry.get("port_names", {})
        if "monitor_port" in entry and not (isinstance(monitor, str) and interface_of(monitor) == monitor):
            fail(path, where, PORT_NUMBER)
        if not isinstance(names, dict) or not all(
                interface_of(number) == number and isinstance(text, str) and not check_port_name(text)
                for number, text in names.items()) or len(set(names.values())) < len(names):
            fail(path, where, 'port_names are the names of its ports, each one different, e.g. { "04" = "logs" }')
        links = _parse_links(path, where, entry.get("links", []), linked)
        tools = tool_names(path, where, "tools", entry.get("tools", []))
        collection[name] = Board(name, entry["type"], entry["id"], note, monitor, names, links, tools)
    return collection


def save(collection):
    lines = ["# The collection of boards, written by familiar (familiar board add, rename, remove, note, tools, port,",
             "# link, unlink). Changes by hand are kept, comments are not.", "", "[familiar]",
             f"format = {toml_string(FORMAT_TEXT)}"]
    for board in collection.values():
        lines += ["", "[[boards]]", f"name = {toml_string(board.name)}",
                  f"type = {toml_string(board.type)}", f"id = {toml_string(board.id)}"]
        if board.note:
            lines.append(f"note = {toml_string(board.note)}")
        if board.tools:
            lines.append(f"tools = [{', '.join(toml_string(tool) for tool in board.tools)}]")
        if board.monitor_port:
            lines.append(f"monitor_port = {toml_string(board.monitor_port)}")
        if board.port_names:
            names = ", ".join(f"{toml_string(number)} = {toml_string(text)}"
                              for number, text in sorted(board.port_names.items()))
            lines.append(f"port_names = {{ {names} }}")
        if board.links:
            lines.append("links = [")
            for link in board.links:
                values = (("name", link.name), ("vid", link.vid), ("pid", link.pid), ("id", link.id))
                text = ", ".join(f"{key} = {toml_string(value)}" for key, value in values if value)
                lines.append(f"    {{ {text} }},")
            lines.append("]")
    paths.write_private(boards_path(), "\n".join(lines) + "\n")
