# SPDX-License-Identifier: Apache-2.0
"""The board types (how familiar recognises a board, where its identifier comes from), of the user and of the project,
and the roles a project allows; the number of a port as familiar writes it."""

import re
from dataclasses import dataclass

from ..common import paths
from ..common.errors import ConfigError
from ..common.template import placeholders
from ..config import reading
from ..config.schema import NAME
from ..config.validate import fail, known, named

HEX4 = re.compile(r"[0-9A-Fa-f]{4}")
INTERFACE = re.compile(r"[0-9a-f]{2}")  # the number of a port of a board
PORT_NUMBER = 'monitor_port is the number of a port, two digits, e.g. "04" (see: familiar board list)'
ID_MODES = ("usb-serial", "ask")
TYPES_FILE = "board-types.toml"
_TYPE_KEYS = {"name": str, "help": str, "vid": str, "pid": str, "id": str, "id_hint": str, "read_id": list,
              "read_id_resets": bool, "reset": (str, list), "monitor_port": str, "serial_port": bool}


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


def interface_of(text):
    """The number of a port as familiar writes it ("4" and "04": "04"; "usb/0": "usb/00"), or None when text is not
    one."""
    link, slash, number = text.rpartition("/")
    number = number.lower().zfill(2)
    if not INTERFACE.fullmatch(number) or (slash and not NAME.fullmatch(link)):
        return None
    return link + slash + number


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
            if not HEX4.fullmatch(entry.get(key, "")):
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
        if "monitor_port" in entry and not INTERFACE.fullmatch(entry["monitor_port"]):
            fail(path, where, PORT_NUMBER)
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


def all_types(project=None):
    """The types of the user and of the project; the same name in both is an error."""
    path = types_path()
    types = {}
    if path.is_file():
        types = parse_types(path, reading.load(path, "board-types").get("types", []), "user")
    if project is not None:
        for name, board_type in project.types.items():
            if name in types:
                raise ConfigError(f"{project.path}: type '{name}' is defined in {path} too; "
                                  "rename one of them")
            types[name] = board_type
    return types
