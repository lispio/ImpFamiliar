# SPDX-License-Identifier: Apache-2.0
"""The boards connected now: their USB serial ports (pyserial) and their USB devices without one (/sys/bus/usb), in
groups of one board each, with the ports of their linked devices; which board of the collection a port is, and the
port the monitor opens."""

from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

USB_DEVICES = Path("/sys/bus/usb/devices")  # Linux: a folder for each USB device
NO_PORT = "usb:"  # what Port.device of a board without a serial port starts with
COMMON_SERIALS = ("0", "0001", "123456", "12345678", "0123456789ABCDEF")  # what makers leave: many devices have them


@dataclass(frozen=True)
class Port:
    device: str
    vid: str  # lowercase hex
    pid: str
    serial: str | None
    manufacturer: str | None
    interface: str = ""  # the number of its USB interface, e.g. "02": the same on every connection; "": not known
    usb: str = ""  # the USB device it belongs to, now (its place, e.g. "3-6.2"): the same for all its ports
    link: str = ""  # the name of the link, for a port of a linked device (connected() says it); "": of the main one

    @property
    def has_port(self):
        return not self.device.startswith(NO_PORT)

    @property
    def number(self):
        """Its number in the board: "04", or "usb/00" for a port of a linked device."""
        return f"{self.link}/{self.interface or '00'}" if self.link else self.interface

    @property
    def identity(self):
        return self.vid, self.pid, (self.serial or "").casefold()

    def describe(self):
        """For messages and the log: the port and the maker, never the identifier."""
        return f"unknown board on {self.device}" + (f" ({self.manufacturer})" if self.manufacturer else "")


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


def _with_links(groups, collection):
    """The groups of by_device, with the ports of the linked devices put to those of their board, after its own (alone,
    when its main device is not connected)."""
    links = {link.identity: (board.name, link.name) for board in collection.values() for link in board.links}
    owners = [None if board_of(ports[0], collection) else links.get(ports[0].identity) for ports in groups]
    times = Counter(owners)
    own, linked = [], {}
    for ports, owner in zip(groups, owners):
        if owner is None or times[owner] > 1:  # two that fit the same link: not known which one it is
            own.append(ports)
        else:
            board_name, link = owner
            linked.setdefault(board_name, []).extend(replace(p, link=link) for p in ports)
    found = []
    for ports in own:
        board = board_of(ports[0], collection)
        found.append(ports + tuple(linked.pop(board.name, ())) if board else ports)
    return found + [tuple(ports) for ports in linked.values()]


def connected(types, collection):
    """The boards connected now, known or not: the ports of each, those of its main USB device first (by_device), then
    those of the linked ones. A board without a serial port is found only when a type says it has none (serial_port =
    false): any other USB device could be a mouse."""
    found = scan()
    places = {p.usb for p in found}  # one that has a port after all is in found already
    found += [p for p in _without_port({(t.vid, t.pid) for t in types.values() if not t.serial_port})
              if p.usb not in places]
    return _with_links(by_device(found), collection)


def main_device(ports):
    """The first port of the main USB device of a board (ports: all it has now), or None: only linked ones are there."""
    return None if ports[0].link else ports[0]


def find_again(port, board=None):
    """The port of the same board now, or None: a board that connects again may get another port. It is known by its
    USB serial number, and its port by the interface; one that does not present itself only by the port it was on.
    A port of a linked device needs its board: the links say every way the device presents itself."""
    if port.link:
        return next((p for ports in connected({}, {board.name: board}) for p in ports if p.number == port.number), None)
    if not port.has_port:
        return next((p for p in _without_port({(port.vid, port.pid)})
                     if (p.serial == port.serial if port.serial else p.device == port.device)), None)
    return next((p for p in scan() if ((p.serial, p.interface) == (port.serial, port.interface) if port.serial
                                       else p.device == port.device)), None)


def types_of(port, types):
    """The types whose USB IDs the port has."""
    return [t for t in types.values() if (t.vid, t.pid) == (port.vid, port.pid)]


def board_of(port, collection):
    """The board of the collection on this port, by the USB serial number (for a linked device: by the link); None if it
    is not known."""
    if port.link:
        return next((b for b in collection.values() if any(link.identity == port.identity for link in b.links)), None)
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
    serial = [p for p in ports if p.has_port]
    number = _monitor_number(ports, board, types)
    if number:
        return next((p for p in serial if p.number == number), None)
    return serial[0] if len(serial) == 1 else None


def why_no_port(ports, board, types):
    """(why monitor_port gives None, whether the user may choose one now)."""
    number, name = _monitor_number(ports, board, types), board.name if board else "the board"
    there = ", ".join(p.number or p.device for p in ports if p.has_port)
    if not there:
        linked = f" now (linked with it: {', '.join(board.link_names)})" if board and board.links else ""
        return f"{name} has no serial port{linked}", False
    if number:
        return f"port {number} of {name}, set for the monitor, is not there now (its ports: {there})", False
    return (f"{name} has several ports and none is set for the monitor: familiar board port "
            f"{board.name if board else 'NAME'} PORT --monitor"), True


def candidates(port, collection, types):
    """For a board that does not present itself: the boards of the collection it may be."""
    names = {t.name for t in types_of(port, types) if t.id == "ask"}
    return [b for b in collection.values() if b.type in names]
