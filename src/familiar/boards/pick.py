# SPDX-License-Identifier: Apache-2.0
"""Choosing the board a command works on.

    --board NAME   a board of the collection
    --role ROLE    a board with this role in the profile
    --extra        with --role: also a board that has the role as an extra role
    --port PORT    the board on this port (also one that is not in the collection): /dev/ttyACM0, or the number ("04")
                   or the user's name ("logs") of a port of the board

Without any of them: the board that is connected, if there is only one. A board that presents itself is known by
its USB serial number. A board that does not cannot be told apart from others of its type, so familiar asks which
board of the collection it is, every time (unless --board says it). Whenever more than one board fits, familiar
asks; without a terminal it refuses and says which option would choose. Never by the USB socket.

A board with several ports is one choice. Its port is the one set for the monitor (familiar board port, or
monitor_port of its type). Without one, which port is asked only when it matters (one_port): for the monitor, and for a
command that uses {port}. A port that is set but not there now is an error, another one is never taken instead.
When the port matters, a board without a serial port is no choice, unless it is the only one that fits.

The port may be of a linked device (familiar board link), e.g. of a USB-UART adapter; {probe} is always the identifier
of the main USB device of the board.
"""

from dataclasses import dataclass

from ..boards import catalog, inventory, usb
from ..common.errors import UsageError
from ..common.ui import TerminalUi
from ..config import profiles


@dataclass(frozen=True)
class Target:
    """The board a run works on: the port it is on now, and what is known of it."""

    port: usb.Port
    board: inventory.Board | None  # None: not in the collection
    role: str | None  # the role it works in: the one of --role, else its own role
    main: str | None = None  # its own role in the profile (not an extra one)
    extra_roles: tuple = ()  # its extra roles in the profile
    device: usb.Port | None = None  # its main USB device; None: not connected, only a linked one is

    def describe(self):
        """For messages and the log: the name and the role, never the identifier."""
        if self.board is None:
            return self.port.describe()
        if self.role and self.role != self.main:
            return f"{self.board.name} (extra role {self.role})"
        return f"{self.board.name}" + (f" (role {self.role})" if self.role else "")

    @property
    def probe(self):
        """The identifier of its main USB device; "" when it is not known."""
        device = self.device or (None if self.port.link else self.port)
        return (device.serial or "") if device else ""

    def values(self, shown=False):
        """The values of the board for a command. shown: to be read by a person, so without the identifier."""
        return {"port": self.port.device, "board": self.board.name if self.board else "", "role": self.role or "",
                "probe": "{probe}" if shown else self.probe}


def _has_role(board, role, roles, extra, also_extra):
    """Whether a board of the collection has the role: as its own role, or as an extra one with also_extra."""
    return roles.get(board.name) == role or (also_extra and role in extra.get(board.name, []))


def _matches(devices, collection, types, roles, extra, board_name, role, also_extra):
    """[(the ports of a board, board or None, sure)]: sure is False when the board was not told by the port itself."""
    found = []
    for ports in devices:
        port = ports[0]
        known = usb.board_of(port, collection)
        options = [(known, True)] if known else [(b, False) for b in usb.candidates(port, collection, types)]
        if known is None and board_name is None and role is None:
            # Not in the collection (or not sure which board it is): only when nothing narrows the choice.
            options.append((None, not options))
        for board, sure in options:
            if board_name is not None and (board is None or board.name != board_name):
                continue
            if role is not None and (board is None or not _has_role(board, role, roles, extra, also_extra)):
                continue
            # A board that does not present itself, named with --board: the user said which board it is.
            found.append((ports, board, sure or board_name is not None))
    return found


def _what(board_name, role, device, also_extra=False):
    parts = [f"board {board_name}" if board_name else "",
             f"role {role}" + (" or extra role" if also_extra else "") if role else "",
             f"port {device}" if device else ""]
    return ", ".join(p for p in parts if p) or "any board"


def _roles_text(board, roles, extra):
    """", role node +nexus" for the question which board; "" without a role."""
    if board is None or board.name not in roles:
        return ""
    return f", role {roles[board.name]}" + "".join(f" +{r}" for r in extra.get(board.name, []))


def _one_port(ports, board, ui):
    """The port of a board with several: the user says which."""
    names, ports = board.port_names if board else {}, [p for p in ports if p.has_port]
    options = [f"port {p.number}: {p.device}" + (f" ({names[p.number]})" if p.number in names else "")
               for p in ports]
    hint = "choose it with --port PORT" + (f", or for good: familiar board port {board.name} PORT --monitor" if board
                                           else "")
    return ports[ui.choose(f"Which port of {board.name if board else 'the board'}?", options, hint)]


def _on_port(devices, text, collection):
    """Each board with only its port text (its number or the user's name for it); the ones without it are left out."""
    found = []
    for ports in devices:
        board = usb.board_of(ports[0], collection)
        names = board.port_names if board else {}
        found += [(p,) for p in ports if p.number == catalog.interface_of(text) or names.get(p.number) == text]
    return found


def pick(profile, project, board_name=None, role=None, device=None, ui=None, also_extra=False, one_port=False):
    """The Target of a command: UsageError when nothing fits, a question when more than one does. also_extra: --role
    also takes a board with that role as an extra role (--extra). one_port: the port matters, so for a board with
    several and none set for the monitor it asks which; else the Target has the first of them."""
    ui = ui or TerminalUi()
    collection = inventory.load()
    if board_name is not None and board_name not in collection:
        raise UsageError(f"no board '{board_name}' in the collection; see: familiar board list --all")
    types = catalog.all_types(project)
    roles, extra = profiles.roles(profile), profiles.extra_roles(profile)
    devices = usb.connected(types, collection)
    mains = {p.device: usb.main_device(ports) for ports in devices for p in ports}
    if device is not None:
        if device.startswith(usb.NO_PORT):  # the place of a board, not one of its ports
            devices = [ports for ports in devices if device in [p.device for p in ports]]
        elif device.startswith("/"):
            devices = [(p,) for ports in devices for p in ports if p.device == device]
        else:
            devices = _on_port(devices, device, collection)
        if not devices:
            raise UsageError(f"no USB serial port {device} now; see: familiar board list")
    found = _matches(devices, collection, types, roles, extra, board_name, role, also_extra)
    if one_port:
        found = [f for f in found if any(p.has_port for p in f[0])] or found
    if not found:
        hint = ""
        if role is not None and not also_extra and any(role in listed for listed in extra.values()):
            hint = f"; boards with {role} as an extra role are chosen with --extra"
        raise UsageError(f"no connected board fits ({_what(board_name, role, device, also_extra)}){hint}; "
                         "see: familiar board list")
    if len(found) == 1 and found[0][2]:
        ports, board, _ = found[0]
    else:
        options = []
        for ports, board, sure in found:
            name = board.name if board else "a board not in the collection"
            options.append(f"{name} on {', '.join(p.device for p in ports)}{_roles_text(board, roles, extra)}"
                           + ("" if sure else " (it does not present itself)"))
        index = ui.choose("Which board?", options, "choose it with --board NAME or --port PORT")
        ports, board, _ = found[index]
    port = ports[0] if device is not None and ports[0].has_port else usb.monitor_port(ports, board, types)
    if port is None and one_port:
        why, may_choose = usb.why_no_port(ports, board, types)
        if not may_choose:
            raise UsageError(why + ("; another one, this time: --port PORT" if any(p.has_port for p in ports) else ""))
        port = _one_port(ports, board, ui)
    port = port or ports[0]
    if board is None:
        return Target(port, None, None)
    main = roles.get(board.name)
    return Target(port, board, role or main, main, tuple(extra.get(board.name, [])), mains[port.device])
