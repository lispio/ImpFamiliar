# SPDX-License-Identifier: Apache-2.0
"""Boards: their types, the user's collection and the ports they are connected to.

Board types say how familiar recognises a board and where its identifier comes from. They are written by the
user in ~/.config/familiar/board-types.toml, and a project may bring its own in its configuration ([[types]]);
the same name in both is an error.

    [[types]]
    name = "esp32c6-usb"
    help = "ESP32-C6, built-in USB JTAG/serial"
    vid = "303a"                    # USB vendor and product ID (hex), as lsusb shows them
    pid = "1001"
    id = "usb-serial"               # the board presents itself: its identifier is the USB serial number
    # id = "ask"                    # it does not (e.g. CH340): familiar asks which board of the collection it is
    id_hint = "esptool.py --port {port} read_mac"            # how the user reads the identifier
    read_id = ["esptool.py", "--port", "{port}", "read_mac"] # what familiar board identify runs
    read_id_resets = true           # reading it resets the board (default: true)
    reset = "rts"                   # how familiar board monitor --reset restarts it: "rts" (familiar pulses
                                    # the RTS line, as esptool does), or a command: ["picotool", "reboot", "-f"]

The collection is the user's boards, one list for every project: ~/.config/familiar/boards.toml, written by
familiar (familiar board add, rename, remove, note), readable only by the user:

    [[boards]]
    name = "nexus-desk"             # the name the user gives; the logs use only this name
    type = "esp32c6-usb"
    id = "..."                      # the identifier: a USB serial number, a MAC address, ...
    note = "loose USB socket"       # optional: the user's short note (one line); never in the log

The role of a board (what it is in one project) is kept in the profile ([roles]), see familiar.profiles.
A board is never recognised by the USB socket it is in: the same board may be in any socket.

A board may have several ports: the ports of one USB device are one board (by_device), e.g. the J-Link of a Nordic
board. The name of a port (/dev/ttyACM0) changes; the number of its USB interface ("00", "02") does not.
"""

import re
from dataclasses import dataclass

from . import config, paths
from .config import NAME, fail, known, named
from .errors import ConfigError, UsageError
from .template import placeholders

_HEX4 = re.compile(r"[0-9A-Fa-f]{4}")
ID_MODES = ("usb-serial", "ask")
TYPES_FILE = "board-types.toml"
BOARDS_FILE = "boards.toml"
_TYPE_KEYS = {"name": str, "help": str, "vid": str, "pid": str, "id": str, "id_hint": str, "read_id": list,
              "read_id_resets": bool, "reset": (str, list)}
_BOARD_KEYS = ("name", "type", "id", "note")  # note is optional
NOTE_MAX = 200  # characters of a note of a board
# A name that looks like an identifier: a MAC address, or a long hexadecimal number (a serial number).
_LOOKS_LIKE_ID = re.compile(r"([0-9A-Fa-f]{2}[:-]?){5}[0-9A-Fa-f]{2}|[0-9A-Fa-f]{8,}")


@dataclass(frozen=True)
class BoardType:
    name: str
    help: str
    vid: str  # lowercase hex
    pid: str
    id: str  # "usb-serial" or "ask"
    id_hint: str
    read_id: tuple  # argument templates; empty: none
    read_id_resets: bool
    source: str  # "user" or "project"
    reset: str | tuple | None = None  # "rts", argument templates, or None: familiar cannot reset it


@dataclass(frozen=True)
class Board:
    name: str
    type: str
    id: str
    note: str = ""  # the user's short note, "" without one


def check_note(note):
    """Why a text cannot be the note of a board, or None: one line, at most NOTE_MAX characters. The answer never holds
    the note."""
    if any(ord(c) < 32 or ord(c) == 127 for c in note):  # new lines, tabs, escapes: they would break the file
        return "a note is one line of text, without control characters (tabs, new lines)"
    if len(note) > NOTE_MAX:
        return f"a note has at most {NOTE_MAX} characters (this one: {len(note)})"
    return None


@dataclass(frozen=True)
class Port:
    device: str
    vid: str  # lowercase hex
    pid: str
    serial: str | None
    manufacturer: str | None
    interface: str = ""  # the number of its USB interface, e.g. "02": the same on every connection; "": not known
    usb: str = ""  # the USB device it belongs to, now (its place, e.g. "3-6.2"): the same for all its ports

    def describe(self):
        """For messages and the log: the port and the maker, never the identifier."""
        return f"unknown board on {self.device}" + (f" ({self.manufacturer})" if self.manufacturer else "")


def check_name(name, what="board"):
    if not NAME.fullmatch(name):
        raise UsageError(f"invalid {what} name '{name}': use only letters, digits, - and _")


def looks_like_id(name, board_id=None):
    """Whether a name may be an identifier: names go to the log, identifiers do not."""
    return bool(_LOOKS_LIKE_ID.search(name)) or (board_id is not None and name.casefold() == board_id.casefold())


def parse_types(path, entries, source):
    """The board types of one file: [[types]] entries."""
    types = {}
    for name, where, entry in named(path, "types", entries, "type"):
        known(path, where, entry, _TYPE_KEYS)
        for key, value in entry.items():
            if not isinstance(value, _TYPE_KEYS[key]):
                kind = {str: "a string", list: "a list of strings", bool: "true or false",
                        (str, list): '"rts" or a list of arguments'}[_TYPE_KEYS[key]]
                fail(path, where, f"{key} must be {kind}")
        for key in ("vid", "pid"):
            if not _HEX4.fullmatch(entry.get(key, "")):
                fail(path, where, f"{key} is required: 4 hex digits, e.g. {key} = \"303a\" (see lsusb)")
        if entry.get("id") not in ID_MODES:
            fail(path, where, 'id is required: "usb-serial" (the board presents itself) or "ask"')
        read_id = entry.get("read_id", [])
        if not all(isinstance(a, str) for a in read_id) or (read_id == [] and "read_id" in entry):
            fail(path, where, 'read_id is a list of arguments, e.g. ["esptool.py", "--port", "{port}", "read_mac"]')
        reset = entry.get("reset")
        if isinstance(reset, str) and reset != "rts":
            fail(path, where, 'reset is "rts" or a list of arguments, e.g. ["picotool", "reboot", "-f"]')
        if isinstance(reset, list) and (not reset or not all(isinstance(a, str) for a in reset)):
            fail(path, where, 'reset is "rts" or a list of arguments, e.g. ["picotool", "reboot", "-f"]')
        for key_name, templates in (("read_id", read_id), ("reset", reset if isinstance(reset, list) else [])):
            for template in templates:
                for key in placeholders(template):
                    if key != "port":
                        fail(path, where, f"{key_name}: unknown value {{{key}}} (known: {{port}})")
        types[name] = BoardType(name, entry.get("help", ""), entry["vid"].lower(), entry["pid"].lower(),
                                entry["id"], entry.get("id_hint", ""), tuple(read_id),
                                entry.get("read_id_resets", True), source,
                                tuple(reset) if isinstance(reset, list) else reset)
    return types


def parse_roles(path, entries):
    """The roles a project allows: [[roles]] entries with name and help."""
    roles = {}
    for name, where, entry in named(path, "roles", entries, "role"):
        known(path, where, entry, ("name", "help"))
        if not isinstance(entry.get("help", ""), str):
            fail(path, where, "help must be a string")
        roles[name] = entry.get("help", "")
    return roles


def types_path():
    return paths.config_dir() / TYPES_FILE


def boards_path():
    return paths.config_dir() / BOARDS_FILE


def all_types(project=None):
    """The types of the user and of the project; the same name in both is an error."""
    path = types_path()
    types = {}
    if path.is_file():
        types = parse_types(path, config.load(path, "board-types").get("types", []), "user")
    if project is not None:
        for name, board_type in project.types.items():
            if name in types:
                raise ConfigError(f"{project.path}: type '{name}' is defined in {path} too; "
                                  "rename one of them")
            types[name] = board_type
    return types


def load():
    """The collection: {name: Board}."""
    path = boards_path()
    if not path.is_file():
        return {}
    collection, ids = {}, set()
    for name, where, entry in named(path, "boards", config.load(path, "boards").get("boards", []), "board"):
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
        collection[name] = Board(name, entry["type"], entry["id"], note)
    return collection


def save(collection):
    lines = ["# The collection of boards, written by familiar (familiar board add, rename, remove, note).",
             "# Changes by hand are kept, comments are not.", "", "[familiar]",
             f"format = {config.toml_string(config.FORMAT_TEXT)}"]
    for board in collection.values():
        lines += ["", "[[boards]]", f"name = {config.toml_string(board.name)}",
                  f"type = {config.toml_string(board.type)}", f"id = {config.toml_string(board.id)}"]
        if board.note:
            lines.append(f"note = {config.toml_string(board.note)}")
    paths.write_private(boards_path(), "\n".join(lines) + "\n")


def scan():
    """The USB serial ports connected now, sorted by device (ports without USB, e.g. ttyS0, are left out)."""
    from serial.tools import list_ports

    return sorted((_port(p) for p in list_ports.comports() if p.vid is not None), key=lambda p: p.device)


def _port(info):
    """A Port from what pyserial says of it; its location: "3-6.2:1.4" (the device 3-6.2, its interface 4), or
    only "3-6.2" for a device with one interface."""
    usb, _, interface = (info.location or "").partition(":")
    number = interface.rpartition(".")[2]
    return Port(info.device, f"{info.vid:04x}", f"{info.pid:04x}", info.serial_number or None,
                info.manufacturer or None, f"{int(number):02x}" if number.isdigit() else "", usb)


def by_device(ports):
    """The ports in groups, one for each USB device: the ports of one board, in the order of their interfaces."""
    groups = {}
    for port in ports:
        groups.setdefault(port.usb or port.device, []).append(port)
    return [tuple(sorted(group, key=lambda p: p.interface)) for group in groups.values()]


def find_again(port):
    """The port of the same board now, or None: a board that connects again may get another port. It is known by its
    USB serial number, and its port by the interface; one that does not present itself only by the port it was on."""
    return next((p for p in scan() if ((p.serial, p.interface) == (port.serial, port.interface) if port.serial
                                       else p.device == port.device)), None)


def types_of(port, types):
    """The types whose USB IDs the port has."""
    return [t for t in types.values() if (t.vid, t.pid) == (port.vid, port.pid)]


def board_of(port, collection):
    """The board of the collection on this port, by the USB serial number; None if it is not known."""
    if not port.serial:
        return None
    for board in collection.values():
        if board.id.casefold() == port.serial.casefold():
            return board
    return None


def candidates(port, collection, types):
    """For a board that does not present itself: the boards of the collection it may be."""
    names = {t.name for t in types_of(port, types) if t.id == "ask"}
    return [b for b in collection.values() if b.type in names]
