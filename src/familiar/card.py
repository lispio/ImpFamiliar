# SPDX-License-Identifier: Apache-2.0
"""The card of a project: what it is, the devices it builds, its documents and its short notes. All of it optional,
written by the people of the project in its configuration:

    [project]
    name = "Imp Lab"                        # default: the name of its folder
    help = "sensor nodes and their hub"
    notes = "doc/notes.txt"                 # a text file: what one often looks for, not the documentation

    [[docs]]
    name = "Getting started"
    link = "doc/getting-started.md"         # a file of the project, or an address: https://...

    [[devices]]                             # a kind of device, not every piece of it (those are boards)
    name = "nexus-headless"
    help = "the hub without a screen"
    group = "hub"                           # the section it is shown in
    board = "Seeed XIAO ESP32-C6"           # the model, as text
    parts = ["AHT10 sensor", "SD card reader"]
    docs = "doc/hardware.md"                # as link in [[docs]]
    wiring = "doc/wiring/nexus-headless.txt"   # a text file: the connections, drawn with characters

The files are in the folder of the configuration file or below it, and are only shown: familiar opens no link. A file
that is not there is a warning (familiar project, familiar doctor), not an error. They may change without a new
question about trust: nothing in them runs.

The drawings may have a folder of their own, so a device gives only the name of its file:

    [paths]
    wiring = "{project}/doc/wiring"         # in the folder of the project

Only the user may have it elsewhere: in [paths] of the profile, or with --path. So the configuration of someone else's
project never points at other files of this computer.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigError

NAME = re.compile(r"[A-Za-z0-9_-]+")
NOTES_LINES = 100  # notes are short: the rest belongs to the documentation
WIRING_LINES = 200
MAX_BYTES = 64 * 1024  # read from one file at most
_DEVICE_KEYS = ("name", "help", "group", "board", "parts", "docs", "wiring")


@dataclass(frozen=True)
class Device:
    name: str
    help: str = ""
    group: str | None = None
    board: str = ""
    parts: tuple = ()
    docs: str | None = None
    wiring: str | None = None


@dataclass(frozen=True)
class Card:
    name: str | None = None
    help: str = ""
    notes: str | None = None
    docs: tuple = ()  # of (name, link)
    devices: dict = None  # name -> Device


def _fail(path, where, message):
    raise ConfigError(f"{path}: {where}: {message}")


def _text(path, where, key, value):
    """One line to show: it goes to a terminal, so no control characters."""
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        _fail(path, where, f"{key} must be one line of text")
    return value


def is_address(link):
    return link.startswith(("https://", "http://"))


def _file(path, where, key, value):
    """A file of the project: relative, never above its folder."""
    _text(path, where, key, value)
    if Path(value).is_absolute() or value.startswith("~") or ".." in Path(value).parts:
        _fail(path, where, f"{key} must be a file in the folder of the project, e.g. \"doc/{key}.txt\"")
    return value


def _link(path, where, key, value):
    _text(path, where, key, value)
    if is_address(value):
        return value
    if "://" in value:
        _fail(path, where, f"{key} must be a file of the project, or an address with https:// or http://")
    return _file(path, where, key, value)


def _entries(path, table, data):
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        _fail(path, table, f"must be a list of entries: [[{table}]]")
    return enumerate(data, 1)


def _known(path, where, entry, allowed):
    for key in entry:
        if key not in allowed:
            _fail(path, where, f"unknown key '{key}' (allowed: {', '.join(sorted(allowed))})")


def _docs(path, data):
    found = []
    for number, entry in _entries(path, "docs", data):
        where = f"docs entry {number}"
        _known(path, where, entry, ("name", "link"))
        found.append((_text(path, where, "name", entry.get("name")), _link(path, where, "link", entry.get("link"))))
    return tuple(found)


def _devices(path, data):
    devices = {}
    for number, entry in _entries(path, "devices", data):
        name = entry.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name):
            _fail(path, f"devices entry {number}", "name is required: letters, digits, - and _")
        where = f"device '{name}'"
        if name in devices:
            _fail(path, where, "this name is used twice")
        _known(path, where, entry, _DEVICE_KEYS)
        values = {key: _text(path, where, key, entry[key]) for key in ("help", "board") if key in entry}
        if "group" in entry:
            if not isinstance(entry["group"], str) or not NAME.fullmatch(entry["group"]):
                _fail(path, where, "group must be a name: letters, digits, - and _ (e.g. hub, nodes)")
            values["group"] = entry["group"]
        if "parts" in entry:
            if not isinstance(entry["parts"], list):
                _fail(path, where, 'parts is a list of texts, e.g. ["AHT10 sensor"]')
            values["parts"] = tuple(_text(path, where, "a part", part) for part in entry["parts"])
        if "docs" in entry:
            values["docs"] = _link(path, where, "docs", entry["docs"])
        if "wiring" in entry:
            values["wiring"] = _file(path, where, "wiring", entry["wiring"])
        devices[name] = Device(name, **values)
    return devices


def parse(path, settings, docs, devices):
    """The Card of a configuration file: settings is its [project], docs and devices its lists."""
    values = {key: _text(path, "[project]", key, settings[key]) for key in ("name", "help") if key in settings}
    if "notes" in settings:
        values["notes"] = _file(path, "[project]", "notes", settings["notes"])
    return Card(docs=_docs(path, docs), devices=_devices(path, devices), **values)


def _inside(folder, name):
    """The file name of the project folder, or None when a symbolic link leads out of it."""
    folder = Path(folder).resolve()
    path = (folder / name).resolve()
    return path if folder in path.parents else None


def link_problem(folder, link):
    """Why a link leads nowhere (None: it does not, or it is an address: those are not checked)."""
    if is_address(link):
        return None
    name = link.partition("#")[0]  # doc/devices.md#nodes: the file
    path = _inside(folder, name)
    if path is None:
        return f"{name} is outside the folder of the project"
    return None if path.exists() else f"{name}: no such file"


def file_problem(folder, name):
    """Why a text file (notes, wiring) cannot be shown, or None."""
    path = _inside(folder, name)
    if path is None:
        return f"{name} is outside its folder, {folder}"
    return None if path.is_file() else f"{name}: no such file in {folder}"


def wiring_folder(proj):
    """Where the drawings are: the path "wiring", or the folder of the project when there is none."""
    return proj.paths.get("wiring", proj.folder)


def check_wiring_folder(path, folder, paths, sources):
    """[paths] wiring of the project itself must be in its folder (symbolic links followed)."""
    if sources.get("wiring") != "project":
        return
    wiring, folder = paths["wiring"].resolve(), Path(folder).resolve()
    if wiring != folder and folder not in wiring.parents:
        _fail(path, "[paths]", 'wiring must be in the folder of the project, e.g. "{project}/doc/wiring"; another '
              "place: [paths] in the profile, or --path")


def _clean(line):
    """A line without what could steer a terminal: the file may come from someone else's repository."""
    return "".join(c for c in line.expandtabs(4) if unicodedata.category(c) not in ("Cc", "Cf")).rstrip()


def read(folder, name, limit):
    """(lines, whether there is more, problem or None) of a text file of the project, as it is, limit lines at most."""
    problem = file_problem(folder, name)
    if problem:
        return [], False, problem
    try:
        with _inside(folder, name).open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        return [], False, f"{name}: cannot be read ({e.strerror})"
    lines = data[:MAX_BYTES].decode("utf-8", errors="replace").splitlines()
    return [_clean(line) for line in lines[:limit]], len(lines) > limit or len(data) > MAX_BYTES, None


def problems(proj):
    """Every file the card of a project names that cannot be shown: [text]. Without the folder of the drawings: that
    folder once, not each of them."""
    folder, card, drawings = proj.folder, proj.card, wiring_folder(proj)
    found = [link_problem(folder, link) for _, link in card.docs]
    for device in card.devices.values():
        found.append(link_problem(folder, device.docs) if device.docs else None)
        if device.wiring:
            found.append(file_problem(drawings, device.wiring) if drawings.is_dir()
                         else f"path wiring: {drawings} is not a folder")
    found.append(file_problem(folder, card.notes) if card.notes else None)
    return list(dict.fromkeys(p for p in found if p))  # the same file named twice: once
