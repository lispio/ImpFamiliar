# SPDX-License-Identifier: Apache-2.0
"""Choosing the board a command works on.

    --board NAME   a board of the collection
    --role ROLE    a board with this role in the profile
    --extra        with --role: also a board that has the role as an extra role
    --port PORT    the board on this port (also one that is not in the collection)

Without any of them: the board that is connected, if there is only one. A board that presents itself is known by
its USB serial number. A board that does not cannot be told apart from others of its type, so familiar asks which
board of the collection it is, every time (unless --board says it). Whenever more than one board fits, familiar
asks; without a terminal it refuses and says which option would choose. Never by the USB socket.

A board with several ports is one choice. Which of them is asked only when the port matters (one_port): for the
monitor, and for a command that uses {port}; --port says it.
"""

from dataclasses import dataclass

from . import boards, profiles
from .ui import TerminalUi
from .errors import UsageError


@dataclass(frozen=True)
class Target:
    """The board a run works on: the port it is on now, and what is known of it."""

    port: boards.Port
    board: boards.Board | None  # None: not in the collection
    role: str | None  # the role it works in: the one of --role, else its own role
    main: str | None = None  # its own role in the profile (not an extra one)
    extra_roles: tuple = ()  # its extra roles in the profile

    def describe(self):
        """For messages and the log: the name and the role, never the identifier."""
        if self.board is None:
            return self.port.describe()
        if self.role and self.role != self.main:
            return f"{self.board.name} (extra role {self.role})"
        return f"{self.board.name}" + (f" (role {self.role})" if self.role else "")

    def values(self):
        return {"port": self.port.device, "board": self.board.name if self.board else "", "role": self.role or ""}


def _has_role(board, role, roles, extra, also_extra):
    """Whether a board of the collection has the role: as its own role, or as an extra one with also_extra."""
    return roles.get(board.name) == role or (also_extra and role in extra.get(board.name, []))


def _matches(devices, collection, types, roles, extra, board_name, role, also_extra):
    """[(the ports of a board, board or None, sure)]: sure is False when the board was not told by the port itself."""
    found = []
    for ports in devices:
        port = ports[0]
        known = boards.board_of(port, collection)
        options = [(known, True)] if known else [(b, False) for b in boards.candidates(port, collection, types)]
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
    options = [f"{p.device} (interface {p.interface})" for p in ports]
    return ports[ui.choose(f"Which port of {board.name if board else 'the board'}?", options,
                           "choose it with --port PORT")]


def pick(profile, project, board_name=None, role=None, device=None, ui=None, also_extra=False, one_port=False):
    """The Target of a command: UsageError when nothing fits, a question when more than one does. also_extra: --role
    also takes a board with that role as an extra role (--extra). one_port: the port matters, so for a board with
    several it asks which; else the Target has the first of them."""
    ui = ui or TerminalUi()
    collection = boards.load()
    if board_name is not None and board_name not in collection:
        raise UsageError(f"no board '{board_name}' in the collection; see: familiar board list --all")
    types = boards.all_types(project)
    roles, extra = profiles.roles(profile), profiles.extra_roles(profile)
    ports = boards.scan()
    if device is not None:
        ports = [p for p in ports if p.device == device]
        if not ports:
            raise UsageError(f"no USB serial port {device} now; see: familiar board list")
    found = _matches(boards.by_device(ports), collection, types, roles, extra, board_name, role, also_extra)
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
    port = _one_port(ports, board, ui) if one_port and len(ports) > 1 else ports[0]
    if board is None:
        return Target(port, None, None)
    main = roles.get(board.name)
    return Target(port, board, role or main, main, tuple(extra.get(board.name, [])))
