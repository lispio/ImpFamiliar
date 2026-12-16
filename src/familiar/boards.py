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
    monitor_port = "04"             # for a board with several ports: the one the monitor opens
    serial_port = false             # a board without one, e.g. an ST-LINK/V2: found by its USB IDs, no monitor

The collection is the user's boards, one list for every project: ~/.config/familiar/boards.toml, written by
familiar (familiar board add, rename, remove, note, port), readable only by the user:

    [[boards]]
    name = "nexus-desk"             # the name the user gives; the logs use only this name
    type = "esp32c6-usb"
    id = "..."                      # the identifier: a USB serial number, a MAC address, ...
    note = "loose USB socket"       # optional: the user's short note (one line); never in the log
    monitor_port = "04"             # optional: the port the monitor opens; goes before the one of its type
    port_names = { "04" = "logs" }  # optional: the user's names for its ports

The role of a board (what it is in one project) is kept in the profile ([roles]), see familiar.profiles.
A board is never recognised by the USB socket it is in: the same board may be in any socket.

A board may have several ports: the ports of one USB device are one board (by_device), e.g. the J-Link of a Nordic
board. The name of a port (/dev/ttyACM0) changes; the number of its USB interface ("00", "02") does not.
A board may also have no serial port: then its Port is only the place of its USB device ("usb:3-6.2", has_port False).
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import config, paths
from .config import NAME, fail, known, named
from .errors import ConfigError, UsageError
from .template import placeholders

_HEX4 = re.compile(r"[0-9A-Fa-f]{4}")
_INTERFACE = re.compile(r"[0-9a-f]{2}")  # the number of a port of a board
ID_MODES = ("usb-serial", "ask")
TYPES_FILE = "board-types.toml"
BOARDS_FILE = "boards.toml"
_TYPE_KEYS = {"name": str, "help": str, "vid": str, "pid": str, "id": str, "id_hint": str, "read_id": list,
              "read_id_resets": bool, "reset": (str, list), "monitor_port": str, "serial_port": bool}
_BOARD_KEYS = ("name", "type", "id", "note", "monitor_port", "port_names")  # from note on: optional
USB_DEVICES = Path("/sys/bus/usb/devices")  # Linux: a folder for each USB device
NO_PORT = "usb:"  # what Port.device of a board without a serial port starts with
NOTE_MAX = 200  # characters of a note of a board
# A name that looks like an identifier: a MAC address, or a long hexadecimal number (a serial number).
_LOOKS_LIKE_ID = re.compile(r"([0-9A-Fa-f]{2}[:-]?){5}[0-9A-Fa-f]{2}|[0-9A-Fa-f]{8,}")


_PORT_NUMBER = 'monitor_port is the number of a port, two digits, e.g. "04" (see: familiar board list)'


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
    monitor_port: str = ""  # the interface of the port the monitor opens, e.g. "04"; "": not said
    serial_port: bool = True  # False: the board has no serial port


@dataclass(frozen=True)
class Board:
    name: str
    type: str
    id: str
    note: str = ""  # the user's short note, "" without one
    monitor_port: str = ""  # as in BoardType; goes before it
    port_names: dict = field(default_factory=dict)  # {interface: the user's name for this port}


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

    @property
    def has_port(self):
        return not self.device.startswith(NO_PORT)

    def describe(self):
        """For messages and the log: the port and the maker, never the identifier."""
        return f"unknown board on {self.device}" + (f" ({self.manufacturer})" if self.manufacturer else "")


def check_name(name, what="board"):
    if not NAME.fullmatch(name):
        raise UsageError(f"invalid {what} name '{name}': use only letters, digits, - and _")


def interface_of(text):
    """The number of a port as familiar writes it ("4" and "04": "04"), or None when text is not one."""
    number = text.lower().zfill(2)
    return number if _INTERFACE.fullmatch(number) else None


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
        if "monitor_port" in entry and not _INTERFACE.fullmatch(entry["monitor_port"]):
            fail(path, where, _PORT_NUMBER)
        if "monitor_port" in entry and entry.get("serial_port") is False:
            fail(path, where, "monitor_port is for a board with a serial port (serial_port = false is here too)")
        for key_name, templates in (("read_id", read_id), ("reset", reset if isinstance(reset, list) else [])):
            for template in templates:
                for key in placeholders(template):
                    if key != "port":
                        fail(path, where, f"{key_name}: unknown value {{{key}}} (known: {{port}})")
        types[name] = BoardType(name, entry.get("help", ""), entry["vid"].lower(), entry["pid"].lower(),
                                entry["id"], entry.get("id_hint", ""), tuple(read_id),
                                entry.get("read_id_resets", True), source,
                                tuple(reset) if isinstance(reset, list) else reset, entry.get("monitor_port", ""),
                                entry.get("serial_port", True))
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
        monitor, names = entry.get("monitor_port", ""), entry.get("port_names", {})
        if "monitor_port" in entry and not (isinstance(monitor, str) and _INTERFACE.fullmatch(monitor)):
            fail(path, where, _PORT_NUMBER)
        if not isinstance(names, dict) or not all(
                _INTERFACE.fullmatch(number) and isinstance(text, str) and not check_port_name(text)
                for number, text in names.items()) or len(set(names.values())) < len(names):
            fail(path, where, 'port_names are the names of its ports, each one different, e.g. { "04" = "logs" }')
        collection[name] = Board(name, entry["type"], entry["id"], note, monitor, names)
    return collection


def save(collection):
    lines = ["# The collection of boards, written by familiar (familiar board add, rename, remove, note, port).",
             "# Changes by hand are kept, comments are not.", "", "[familiar]",
             f"format = {config.toml_string(config.FORMAT_TEXT)}"]
    for board in collection.values():
        lines += ["", "[[boards]]", f"name = {config.toml_string(board.name)}",
                  f"type = {config.toml_string(board.type)}", f"id = {config.toml_string(board.id)}"]
        if board.note:
            lines.append(f"note = {config.toml_string(board.note)}")
        if board.monitor_port:
            lines.append(f"monitor_port = {config.toml_string(board.monitor_port)}")
        if board.port_names:
            names = ", ".join(f"{config.toml_string(number)} = {config.toml_string(text)}"
                              for number, text in sorted(board.port_names.items()))
            lines.append(f"port_names = {{ {names} }}")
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


def _usb_text(folder, name):
    try:
        return (folder / name).read_bytes().decode(errors="replace").removesuffix("\n")
    except OSError:  # a device without this text, or one that has just gone
        return ""


def _serial(text):
    """A USB serial number that can be written down: one with other characters than printable ASCII (an old ST-LINK/V2
    gives its 12 bytes as they are) becomes their hex codes, as OpenOCD and the tools of ST write it."""
    if text.isascii() and text.isprintable():
        return text or None
    return "".join(f"{ord(c) & 0xff:02X}" for c in text)


def _without_port(usb_ids):
    """The USB devices with one of these (vid, pid), as Ports without a serial port."""
    found = []
    for folder in sorted(USB_DEVICES.glob("*")):
        vid, pid = _usb_text(folder, "idVendor"), _usb_text(folder, "idProduct")
        if (vid, pid) in usb_ids:
            found.append(Port(NO_PORT + folder.name, vid, pid, _serial(_usb_text(folder, "serial")),
                              _usb_text(folder, "manufacturer").strip() or None, usb=folder.name))
    return found


def connected(types):
    """The boards connected now, known or not: the ports of each (by_device). A board without a serial port is found
    only when a type says it has none (serial_port = false): any other USB device could be a mouse."""
    found = scan()
    places = {p.usb for p in found}  # one that has a port after all is in found already
    return by_device(found + [p for p in _without_port({(t.vid, t.pid) for t in types.values() if not t.serial_port})
                              if p.usb not in places])


def find_again(port):
    """The port of the same board now, or None: a board that connects again may get another port. It is known by its
    USB serial number, and its port by the interface; one that does not present itself only by the port it was on."""
    if not port.has_port:
        return next((p for p in _without_port({(port.vid, port.pid)})
                     if (p.serial == port.serial if port.serial else p.device == port.device)), None)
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


def _monitor_number(ports, board, types):
    """The number of the port set for the monitor: for the board, else by its type (for an unknown board: the only type
    that fits); "" when none is set."""
    if board is not None:
        return board.monitor_port or (types[board.type].monitor_port if board.type in types else "")
    matching = types_of(ports[0], types)
    return matching[0].monitor_port if len(matching) == 1 else ""


def monitor_port(ports, board, types):
    """The port of a board (ports: all it has now) that the monitor opens: the one set, or the only one. None when it
    has several and none is set, when the one set is not there now (never another one instead), or when it has no serial
    port (why_no_port)."""
    if not ports[0].has_port:
        return None
    number = _monitor_number(ports, board, types)
    if number:
        return next((p for p in ports if p.interface == number), None)
    return ports[0] if len(ports) == 1 else None


def why_no_port(ports, board, types):
    """(why monitor_port gives None, whether the user may choose one now)."""
    number, name = _monitor_number(ports, board, types), board.name if board else "the board"
    if not ports[0].has_port:
        return f"{name} has no serial port", False
    if number:
        there = ", ".join(p.interface or p.device for p in ports)
        return f"port {number} of {name}, set for the monitor, is not there now (its ports: {there})", False
    return (f"{name} has several ports and none is set for the monitor: familiar board port "
            f"{board.name if board else 'NAME'} PORT --monitor"), True


def candidates(port, collection, types):
    """For a board that does not present itself: the boards of the collection it may be."""
    names = {t.name for t in types_of(port, types) if t.id == "ask"}
    return [b for b in collection.values() if b.type in names]
