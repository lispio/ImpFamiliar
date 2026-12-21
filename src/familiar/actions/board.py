# SPDX-License-Identifier: Apache-2.0
"""The boards: the connected ports, your collection (one for every project), the board types, the roles in a profile.

The identifier of a board (MAC, USB serial number) never goes to a message or to the log without --debug: boards
are named by your name for them, their port or their maker.
"""

import dataclasses

from .. import boards, pick, ports, profiles, project, runner
from ..errors import FamiliarError, UsageError
from . import history


def types(ctx):
    """Every board type: yours (board-types.toml), then those of the project."""
    return boards.all_types(ctx.project)


def role_of(ctx, name):
    """The role of a board in the profile of this run, or None."""
    return profiles.roles(ctx.profile).get(name)


def extra_roles_of(ctx, name):
    """The extra roles of a board in the profile of this run: [] without them."""
    return profiles.extra_roles(ctx.profile).get(name, [])


def in_use(device):
    """The programs that have the port open now (not this familiar), e.g. ["picocom", "familiar monitor"]."""
    return ["familiar monitor" if h.familiar_monitor else h.name for h in ports.holders(device)]


def _links(board, connected=()):
    """The linked USB devices of a board: the name of each, and whether it is one of the connected ones."""
    return [{"name": name, "connected": name in connected} for name in (board.link_names if board else [])]


def _row(ctx, ports, collection, known_types):
    """The row of a connected board: ports are all it has, with those of the linked devices; port is the one for the
    monitor, or the first of them when it is not known which that is."""
    board, users = boards.board_of(ports[0], collection), {p.device: in_use(p.device) for p in ports if p.has_port}
    monitored, names = boards.monitor_port(ports, board, known_types), board.port_names if board else {}
    port = monitored or next((p for p in ports if p.has_port), ports[0])
    device = boards.main_device(ports)
    matching = boards.types_of(device, known_types) if device else []
    row = {"port": port.device, "manufacturer": device.manufacturer if device else None,
           "board": None, "role": None, "extra_roles": [],
           "type": None, "types": [t.name for t in matching], "id": None, "candidates": None,
           "in_use": list(dict.fromkeys(name for names in users.values() for name in names)), "note": None,
           "ports": [{"port": p.device, "interface": p.number or None, "name": names.get(p.number),
                      "monitor": p is monitored, "in_use": users[p.device]} for p in ports if p.has_port],
           "main_connected": device is not None,
           "links": _links(board, {p.link for p in ports})}
    if board is not None:
        row.update(board=board.name, role=role_of(ctx, board.name), extra_roles=extra_roles_of(ctx, board.name),
                   type=board.type, note=board.note or None)
        return row
    if port.serial and not any(t.id == "ask" for t in matching):
        row["id"] = port.serial  # unknown and presents itself: shown, so the user can add it
        return row
    row["candidates"] = [b.name for b in boards.candidates(port, collection, known_types)]
    return row


def list_all(ctx, all_=False):
    """The connected boards, known or not, each with its ports and the programs that use them; all_: also the boards
    that are not connected (port None). A board without a serial port has no ports, and port is its place on the USB
    ("usb:3-6.2"). links, main_connected: the linked USB devices of the board, and which of its devices are there.
    last_run, last_used: from the history of the board, in every profile."""
    collection, known_types = boards.load(), types(ctx)
    rows = [_row(ctx, ports, collection, known_types) for ports in boards.connected(known_types, collection)]
    if all_:
        connected = {r["board"] for r in rows}
        for board in collection.values():
            if board.name not in connected:
                rows.append({"port": None, "manufacturer": None, "board": board.name,
                             "role": role_of(ctx, board.name), "extra_roles": extra_roles_of(ctx, board.name),
                             "type": board.type, "types": [], "id": None,
                             "candidates": None, "in_use": [], "note": board.note or None, "ports": [],
                             "main_connected": False, "links": _links(board)})
    latest = history.latest(ctx, [r["board"] for r in rows if r["board"]])
    for row in rows:
        run, used = latest.get(row["board"], (None, None))
        row["last_run"] = run and {key: run[key] for key in ("time", "command", "variant", "result")}
        row["last_used"] = used
    return rows


def type_rows(ctx):
    return [{"name": t.name, "source": t.source, "vid": t.vid, "pid": t.pid, "id": t.id, "help": t.help,
             "id_hint": t.id_hint, "read_id": list(t.read_id), "read_id_resets": t.read_id_resets,
             "monitor_port": t.monitor_port or None, "serial_port": t.serial_port}
            for t in types(ctx).values()]


def _ports_with(ctx, device):
    """All the ports of the board that has this one."""
    for ports in boards.connected(types(ctx), boards.load()):
        if device in [p.device for p in ports]:
            return ports
    raise UsageError(f"no USB serial port {device} now; see: familiar board list")


def find_port(ctx, device):
    return next(p for p in _ports_with(ctx, device) if p.device == device)


def type_for(known_types, port, name):
    """The board type: the one named, else the only one that fits the USB IDs of the port."""
    if name:
        if name not in known_types:
            raise UsageError(f"no board type '{name}'; see: familiar board types")
        return known_types[name]
    matching = boards.types_of(port, known_types)
    if not matching:
        raise UsageError(f"no board type for USB {port.vid}:{port.pid} ({port.device}): write one in "
                         f"{boards.types_path()}, see: familiar board types")
    if len(matching) > 1:
        raise UsageError(f"several board types fit {port.device} ({', '.join(t.name for t in matching)}): "
                         "choose one with --type")
    return matching[0]


def _id_hint(board_type, device):
    hint = board_type.id_hint.replace("{port}", device or "PORT") if board_type.id_hint else ""
    via = f" (e.g. {hint})" if hint else ""
    read = " or with familiar board identify" if board_type.read_id else ""
    return f"read its identifier{via}{read}, then add --id ID"


def add(ctx, name, port=None, type_name=None, board_id=None):
    """Add a board to the collection: the one on port, or the only unknown board that presents itself, or one
    given by its identifier and type."""
    boards.check_name(name)
    collection, known_types = boards.load(), types(ctx)
    if name in collection:
        raise UsageError(f"board '{name}' is in the collection already")
    found = find_port(ctx, port) if port else None
    if found is not None and found.link:
        owner = boards.board_of(found, collection).name
        raise UsageError(f"{port} is of a device linked with board '{owner}': unlink it first: "
                         f"familiar board unlink {owner} {found.link}")
    if found is None and board_id is None:
        unknown = [ports[0] for ports in boards.connected(known_types, collection)
                   if ports[0].serial and boards.board_of(ports[0], collection) is None]
        if len(unknown) != 1:
            what = "no unknown board" if not unknown else "several unknown boards"
            raise UsageError(f"{what} connected: give --port PORT (see: familiar board list), or --id ID")
        found = unknown[0]
    if found is None and type_name is None:
        raise UsageError("with --id and without --port, give --type too; see: familiar board types")
    board_type = type_for(known_types, found, type_name)
    if board_id is None:
        if board_type.id != "usb-serial" or not found.serial:
            raise UsageError(f"the board on {found.device} does not present itself: "
                             f"{_id_hint(board_type, found.device)}")
        board_id = found.serial
    if any(b.id.casefold() == board_id.casefold() for b in collection.values()):
        raise UsageError("this board is in the collection already, under another name; see: familiar board list --all")
    if boards.looks_like_id(name, board_id):
        ctx.ui.notice(f"warning: the name '{name}' looks like an identifier (MAC or serial number); "
                      "the name goes to the logs, so a name like nexus-desk is safer: familiar board rename")
    collection[name] = boards.Board(name, board_type.name, board_id)
    boards.save(collection)
    ctx.log.info("board added: %s (%s)", name, board_type.name)
    ctx.log.debug("board %s: id %s", name, board_id)
    history.add(ctx, "added", name)
    return {"name": name, "type": board_type.name}


def _board(collection, name):
    if name not in collection:
        raise UsageError(f"no board '{name}' in the collection; see: familiar board list --all")
    return collection[name]


def rename(ctx, old, new):
    """A new name for a board of the collection; its roles in every profile follow it."""
    collection = boards.load()
    board = _board(collection, old)
    boards.check_name(new)
    if new in collection:
        raise UsageError(f"board '{new}' is in the collection already")
    collection = {(new if n == old else n): (dataclasses.replace(b, name=new) if n == old else b)
                  for n, b in collection.items()}
    profiles.rename_board(old, new)  # first: a damaged profile stops it before anything has changed
    boards.save(collection)
    ctx.log.info("board renamed: %s -> %s", old, new)
    history.add(ctx, "renamed", new, old_name=old)
    return {"old": old, "new": new, "type": board.type}


def remove(ctx, name, yes=False):
    """Remove a board from the collection, with its roles in every profile, after a yes."""
    collection = boards.load()
    _board(collection, name)
    if not ctx.ui.confirm(f"Remove board '{name}' from the collection, with its roles in every profile?", yes=yes):
        ctx.log.info("board not removed: %s (the user said no)", name)
        raise FamiliarError(f"board '{name}' was not removed")
    del collection[name]
    profiles.forget_board(name)  # first, as in rename
    boards.save(collection)
    ctx.log.info("board removed: %s", name)
    history.add(ctx, "removed", name)
    return {"name": name}


def project_roles(ctx):
    """{role: what it means}: the roles of the project's [[roles]], {} without them."""
    return dict(ctx.project.roles) if ctx.project else {}


def allowed_roles(ctx):
    """{role: what it means ("" when not said)}: the roles of the project, then those defined in the profile of this
    run; {} when none is defined: then any name is allowed."""
    found = project_roles(ctx)
    for role, meaning in profiles.defined_roles(ctx.profile).items():
        found.setdefault(role, meaning)
    return found


def _check_role(ctx, role):
    """A valid role name, and a defined one if any role is defined (in the project or in the profile)."""
    boards.check_name(role, "role")
    allowed = allowed_roles(ctx)
    if allowed and role not in allowed:
        raise UsageError(f"no role '{role}' (roles: {', '.join(allowed)}); add it: familiar role add {role}")


def _roles_now(ctx, name):
    """What set_role, add_extra and remove_extra return: the board, its role and its extra roles."""
    return {"name": name, "role": role_of(ctx, name), "extra_roles": extra_roles_of(ctx, name)}


def _roles_changed(ctx, name):
    """The new roles of a board go to its history; the result of the action."""
    now = _roles_now(ctx, name)
    history.add(ctx, "role", name, role=now["role"], extra_roles=",".join(now["extra_roles"]) or None)
    return now


def set_role(ctx, name, role=None, clear=False):
    """The role of a board in the profile of this run (role None and clear: no role); with roles defined, only one
    of them. A board with extra roles keeps its role: they go first (remove_extra)."""
    _board(boards.load(), name)
    if clear == (role is not None):
        raise UsageError("give a ROLE, or --clear")
    extra = extra_roles_of(ctx, name)
    if role is None and extra:
        raise UsageError(f"board '{name}' has extra roles ({', '.join(extra)}): remove them first: "
                         f"familiar board role {name} --remove-extra ROLE")
    if role is not None:
        _check_role(ctx, role)
        if role in extra:
            raise UsageError(f"{role} is an extra role of board '{name}': remove it first: "
                             f"familiar board role {name} --remove-extra {role}")
    profiles.set_role(ctx.profile, name, role)
    if role is None:
        ctx.log.info("role cleared: %s", name)
    else:
        ctx.log.info("role set: %s = %s", name, role)
    return _roles_changed(ctx, name)


def add_extra(ctx, name, role):
    """An extra role for a board that has a role, in the profile of this run."""
    _board(boards.load(), name)
    _check_role(ctx, role)
    own, extra = role_of(ctx, name), extra_roles_of(ctx, name)
    if own is None:
        raise UsageError(f"board '{name}' has no role: give it a role first: familiar board role {name} ROLE")
    if role == own:
        raise UsageError(f"{role} is the role of board '{name}' already")
    if role in extra:
        raise UsageError(f"{role} is an extra role of board '{name}' already")
    profiles.set_extra_roles(ctx.profile, name, extra + [role])
    ctx.log.info("extra role added: %s + %s", name, role)
    return _roles_changed(ctx, name)


def remove_extra(ctx, name, role):
    """Take an extra role of a board away, in the profile of this run."""
    _board(boards.load(), name)
    extra = extra_roles_of(ctx, name)
    if role not in extra:
        has = f" (extra roles: {', '.join(extra)})" if extra else " (it has no extra roles)"
        raise UsageError(f"{role} is not an extra role of board '{name}'{has}")
    profiles.set_extra_roles(ctx.profile, name, [r for r in extra if r != role])
    ctx.log.info("extra role removed: %s - %s", name, role)
    return _roles_changed(ctx, name)


HELP_MAX = boards.NOTE_MAX


def _check_help(meaning):
    """What a role means: one line, at most HELP_MAX characters."""
    if any(ord(c) < 32 or ord(c) == 127 for c in meaning):
        raise UsageError("what a role means is one line of text, without control characters (tabs, new lines)")
    if len(meaning) > HELP_MAX:
        raise UsageError(f"what a role means has at most {HELP_MAX} characters (this one: {len(meaning)})")


def _role_row(ctx, role):
    """What add_role and set_role_help return: the role, what it means, where it is defined."""
    meaning = allowed_roles(ctx).get(role)
    return {"name": role, "help": meaning or None, "source": "project" if role in project_roles(ctx) else "profile"}


def _not_of_the_project(ctx, role, what):
    if role in project_roles(ctx):
        raise UsageError(f"{role} is a role of {ctx.project.path.name}: {what} there")


def add_role(ctx, role, meaning=""):
    """Define a role in the profile of this run, with what it means (may be empty). What it means is the user's own
    text, as a note: it never goes to the log, only that the role was added."""
    boards.check_name(role, "role")
    meaning = (meaning or "").strip()
    _check_help(meaning)
    _not_of_the_project(ctx, role, "it is defined")
    if role in profiles.defined_roles(ctx.profile):
        raise UsageError(f"role '{role}' is defined already; what it means: familiar role help {role} TEXT")
    profiles.set_defined_role(ctx.profile, role, meaning)
    ctx.log.info("role added: %s", role)
    return _role_row(ctx, role)


def set_role_help(ctx, role, meaning=""):
    """What a role of the profile means (empty: not said)."""
    meaning = (meaning or "").strip()
    _check_help(meaning)
    _not_of_the_project(ctx, role, "change what it means")
    if role not in profiles.defined_roles(ctx.profile):
        raise UsageError(f"no role '{role}' defined in profile {ctx.profile}; see: familiar role list")
    profiles.set_defined_role(ctx.profile, role, meaning)
    ctx.log.info("role help changed: %s", role)
    return _role_row(ctx, role)


def remove_role(ctx, role):
    """Take a role of the profile away; not while a board has it (as its role or an extra one)."""
    _not_of_the_project(ctx, role, "take it away")
    if role not in profiles.defined_roles(ctx.profile):
        raise UsageError(f"no role '{role}' defined in profile {ctx.profile}; see: familiar role list")
    users = sorted({b for b, r in profiles.roles(ctx.profile).items() if r == role}
                   | {b for b, listed in profiles.extra_roles(ctx.profile).items() if role in listed})
    if users:
        raise UsageError(f"role '{role}' is used by: {', '.join(users)}; take it away from them first "
                         f"(familiar board role BOARD --clear, or --remove-extra {role})")
    profiles.set_defined_role(ctx.profile, role, None)
    ctx.log.info("role removed: %s", role)
    return {"name": role}


def roles(ctx):
    """familiar role list: the roles of the project, then those defined in the profile of this run, then the other
    roles boards have in it; for each, what it means, where it is defined (source: "project", "profile", None), and
    the boards with it as their role and as an extra role. allowed is False for a role not defined while others are
    (with none defined, any name is allowed)."""
    defined = allowed_roles(ctx)
    from_project = project_roles(ctx)
    own, extra = profiles.roles(ctx.profile), profiles.extra_roles(ctx.profile)
    used = set(own.values()) | {r for listed in extra.values() for r in listed}
    names = list(defined) + sorted(used - set(defined))
    return [{"name": role, "help": defined.get(role) or None,
             "source": "project" if role in from_project else "profile" if role in defined else None,
             "allowed": not defined or role in defined,
             "boards": sorted(b for b, r in own.items() if r == role),
             "extra_boards": sorted(b for b, listed in extra.items() if role in listed)}
            for role in names]


def no_roles(profile):
    return f"no roles: none defined (familiar role add NAME) and no board has a role in profile {profile}"


def role_about(row, file, profile):
    """(what it means, [where it is from, the boards with it]) of a row of roles(); file: the project's file name."""
    meaning = row["help"] or ""
    if not row["allowed"]:
        meaning = f"warning: not defined; add it: familiar role add {row['name']}"
    parts = [{"project": f"from {file}", "profile": f"from profile {profile}"}.get(row["source"])]
    if row["boards"]:
        parts.append(f"role of: {', '.join(row['boards'])}")
    if row["extra_boards"]:
        parts.append(f"extra role of: {', '.join(row['extra_boards'])}")
    if not row["boards"] and not row["extra_boards"]:
        parts.append("no board has it")
    return meaning, [p for p in parts if p]


def roles_lines(rows, file, profile):
    """The lines of familiar role list, from the rows of roles()."""
    if not rows:
        return [no_roles(profile)]
    width = max(len(r["name"]) for r in rows)
    lines = []
    for r in rows:
        meaning, parts = role_about(r, file, profile)
        lines += [f"{r['name']:<{width}}  {meaning}".rstrip(), "    " + "; ".join(parts)]
    return lines


def set_note(ctx, name, note=None, clear=False):
    """The note of a board of the collection (note None and clear: no note). The note is the user's own text: it
    never goes to the log, only that it changed."""
    collection = boards.load()
    _board(collection, name)
    if clear == (note is not None):
        raise UsageError("give a NOTE, or --clear")
    note = (note or "").strip()
    if not clear and not note:
        raise UsageError("the note is empty; to take it away: --clear")
    problem = boards.check_note(note)
    if problem:
        raise UsageError(problem)
    collection[name] = dataclasses.replace(collection[name], note=note)
    boards.save(collection)
    ctx.log.info("board note %s: %s", "cleared" if clear else "changed", name)
    return {"name": name, "note": note or None}


def set_port(ctx, name, number, monitor=False, port_name=None, clear=False):
    """A port of a board of the collection: the one the monitor opens, the user's name for it; or neither (clear). A
    port the connected board does not have is only warned about: its ports may come and go."""
    collection, known_types = boards.load(), types(ctx)
    board = _board(collection, name)
    if clear == (monitor or port_name is not None):
        raise UsageError("give --monitor, --name NAME or both, or --clear")
    interface = boards.interface_of(number)
    if interface is None:
        raise UsageError(f"'{number}' is not the number of a port, e.g. 04 or usb/00; see: familiar board list")
    names = {n: text for n, text in board.port_names.items() if n != interface or not (clear or port_name)}
    if port_name is not None:
        problem = boards.check_port_name(port_name)
        if problem:
            raise UsageError(problem)
        if port_name in names.values():
            raise UsageError(f"another port of board '{name}' is called '{port_name}' already")
        names[interface] = port_name
    chosen = interface if monitor else "" if clear and board.monitor_port == interface else board.monitor_port
    collection[name] = dataclasses.replace(board, monitor_port=chosen, port_names=names)
    now = next((found for found in boards.connected(known_types, collection)
                if boards.board_of(found[0], collection) == collection[name]), ())
    if now and not clear and interface not in [p.number for p in now]:
        there = ", ".join(p.number or p.device for p in now if p.has_port) or "none"
        ctx.ui.notice(f"warning: board '{name}' has no port {interface} now (its ports: {there})")
    boards.save(collection)
    ctx.log.info("board port %s: %s %s", "cleared" if clear else "changed", name, interface)
    board_type = known_types.get(board.type)
    return {"name": name, "port": interface, "port_name": names.get(interface),
            "monitor": (chosen or (board_type.monitor_port if board_type else "")) == interface}


def link(ctx, name, device, link_name):
    """Link the USB device with the port device with a board: from now on its ports are ports of the board. The same
    link_name again: another way the same device presents itself (it depends on the program of the processor)."""
    collection, known_types = boards.load(), types(ctx)
    board = _board(collection, name)
    boards.check_name(link_name, "link")
    found = find_port(ctx, device)
    owner = boards.board_of(found, collection)
    if found.link:
        raise UsageError(f"{device} is linked with board '{owner.name}' already, as '{found.link}'")
    if owner is not None:
        raise UsageError(f"{device} is a port of board '{owner.name}' of the collection, so it cannot be linked")
    if not found.has_port:
        raise UsageError(f"{device} has no serial port: only a device with one can be linked")
    for other in collection.values():
        if any(known.identity == found.identity for known in other.links):
            raise UsageError(f"a device that presents itself the same way is linked with board '{other.name}' already: "
                             "familiar cannot tell them apart; connect only one of them")
    now = next((p.device for ports in boards.connected(known_types, collection) for p in ports
                if p.link == link_name and boards.board_of(p, collection) == board), None)
    if now:
        raise UsageError(f"'{link_name}' of board '{name}' is connected now, on {now}: {device} is another device, "
                         "give it another name")
    if boards.looks_like_id(link_name, found.serial):
        ctx.ui.notice(f"warning: the name '{link_name}' looks like an identifier (MAC or serial number); the name goes "
                      "to the logs, so a name like usb or uart is safer")
    if not found.serial or found.serial.upper() in boards.COMMON_SERIALS:
        ctx.ui.notice(f"warning: {device} has {'a common' if found.serial else 'no'} USB serial number: any device "
                      f"like it is taken for '{link_name}' of board '{name}'; with two of them connected, neither is")
    collection[name] = board = dataclasses.replace(
        board, links=(*board.links, boards.Link(link_name, found.vid, found.pid, found.serial or "")))
    boards.save(collection)
    ctx.log.info("board linked: %s + %s", name, link_name)
    ctx.log.debug("board %s: %s is id %s", name, link_name, found.serial)
    ports = next(p for p in boards.connected(known_types, collection) if device in [port.device for port in p])
    monitored = boards.monitor_port(ports, board, known_types)
    return {"name": name, "link": link_name, "ports": [p.number for p in ports if p.link == link_name],
            "monitor": monitored.number or monitored.device if monitored else None}


def unlink(ctx, name, link_name):
    """Take a linked USB device away from a board, with what was set for its ports."""
    collection = boards.load()
    board = _board(collection, name)
    if link_name not in board.link_names:
        has = f" (linked: {', '.join(board.link_names)})" if board.links else " (nothing is linked with it)"
        raise UsageError(f"no '{link_name}' is linked with board '{name}'{has}")
    its = f"{link_name}/"
    collection[name] = dataclasses.replace(
        board, links=tuple(known for known in board.links if known.name != link_name),
        monitor_port="" if board.monitor_port.startswith(its) else board.monitor_port,
        port_names={number: text for number, text in board.port_names.items() if not number.startswith(its)})
    boards.save(collection)
    ctx.log.info("board unlinked: %s - %s", name, link_name)
    return {"name": name, "link": link_name}


def details(ctx, key, show_id=False):
    """Everything familiar knows of one board: the row of list_all (key: the name of a board of the collection, or
    the port of an unknown one), its board type and USB IDs; the identifier only with --debug, or show_id (the user
    asks to see it on the screen: logged, without the identifier). has_id: whether there is one to show."""
    row = next((r for r in list_all(ctx, all_=True) if (r["board"] or r["port"]) == key), None)
    if row is None:
        raise UsageError(f"no board '{key}'; see: familiar board list --all")
    type_name = row["type"] or (row["types"][0] if len(row["types"]) == 1 else None)
    board_type = types(ctx).get(type_name)
    port = boards.main_device(_ports_with(ctx, row["port"])) if row["port"] else None
    board = boards.load().get(row["board"]) if row["board"] else None
    identifier = board.id if board else (port.serial if port else None)
    if show_id and identifier is not None:
        ctx.log.info("board id shown on screen: %s", row["board"] or row["port"])
    return dict(row, type=type_name, type_help=board_type.help if board_type else None,
                role_help=allowed_roles(ctx).get(row["role"]) or None,
                id_kind=board_type.id if board_type else None, id_hint=board_type.id_hint if board_type else None,
                usb=f"{port.vid}:{port.pid}" if port else None, has_id=identifier is not None,
                id=identifier if ctx.debug or show_id else None)


def target(ctx, command=None, board=None, role=None, port=None, also_extra=False):
    """The board a run works on (pick.Target): for a command with board = true, or the monitor (command None).
    None for a command that does not work on a board; then --board, --role, --port and --extra are an error.
    also_extra (--extra): --role also takes a board with that role as an extra role."""
    given = [o for o, v in (("--board", board), ("--role", role), ("--port", port), ("--extra", also_extra)) if v]
    if command is not None and not command.board:
        if given:
            raise UsageError(f"command '{command.name}' does not work on a board ({', '.join(given)})")
        return None
    if also_extra and role is None:
        raise UsageError("--extra goes with --role: e.g. --role nexus --extra also takes the boards with nexus as an "
                         "extra role")
    chosen = pick.pick(ctx.profile, ctx.project, board, role, port, ctx.ui, also_extra,
                       one_port=command is None or project.uses(command, "port"))
    if command is not None and no_probe(command, chosen):
        raise UsageError(no_probe(command, chosen))
    return chosen


def no_probe(command, chosen):
    """Why the command cannot have the {probe} it uses, or None."""
    if not project.uses(command, "probe") or chosen.probe:
        return None
    if chosen.port.link and chosen.device is None:
        return (f"the main USB device of {chosen.describe()} is not connected, only '{chosen.port.link}', so {{probe}} "
                f"of '{command.name}' is not known")
    return f"{chosen.describe()} has no USB serial number, so {{probe}} of '{command.name}' is not known"


def which_board_warnings(ctx, command, chosen):
    """A warning when the command does not say which board it works on (it uses no value of the board) and another one
    of the same USB maker is connected: a tool that finds its board or its probe by itself may take the other one."""
    if project.uses(command, *project.BOARD_VALUES):
        return []
    device = chosen.device or chosen.port
    if device.link:
        return [f"'{command.name}' does not say which board it works on, and the main USB device of this one is not "
                f"connected, only '{device.link}': it may work on another board."]
    collection, others = boards.load(), []
    for found in boards.connected(types(ctx), collection):
        if found[0].vid == device.vid and not found[0].link and chosen.port.device not in [p.device for p in found]:
            known = boards.board_of(found[0], collection)
            others.append(known.name if known else found[0].describe())
    if not others:
        return []
    return [f"'{command.name}' does not say which board it works on, and one of the same USB maker is connected too "
            f"({', '.join(others)}): it may work on that one. {{probe}} in the command says which."]


def port_state(ctx, chosen):
    """Who uses the port of a target: (the familiar monitors of other processes, the names of the actions of this view
    that give it up, a warning for each kind of them); an error when something else uses it."""
    device = chosen.port.device
    here = ctx.ui.port_users(device)  # [(name, yields)]: the other actions of this view on the port
    blocking = [name for name, yields in here if not yields]
    if blocking:
        raise FamiliarError(f"port {device} is in use here by {', '.join(blocking)}: wait until it ends")
    warnings = []
    yielding = [name for name, yields in here if yields]
    if yielding:
        warnings.append(f"The port is used here by {', '.join(yielding)}: it will wait, and go on when this ends.")
    holders = ports.holders(device)
    others = [h for h in holders if not h.familiar_monitor]
    if others:
        users = ", ".join(f"{h.name} (PID {h.pid})" for h in others)
        raise FamiliarError(f"port {device} is in use by {users}: close it first")
    if holders:
        pids = ", ".join(str(h.pid) for h in holders)
        warnings.append(f"The port is used by a familiar monitor (PID {pids}): it will be stopped "
                        "(its saved output stays).")
    return holders, yielding, warnings


def warning_lines(chosen, warnings):
    """The warnings about a board, as they are shown before the question."""
    return [f"familiar: {chosen.describe()}: {warning}" for warning in warnings]


def before_board(ctx, chosen, what, warnings, yes=False):
    """Before something touches a board: its port must be free (a familiar monitor on it is stopped, after a yes);
    every warning is shown and asked about, and a no does nothing. A view that runs several actions at once (the
    TUI) says which of its own actions use the port: one that cannot give it up refuses, a monitor gives it up
    after the yes and goes on when this action ends; then the port is this action's (ctx.ui.take_port)."""
    holders, yielding, in_use_warnings = port_state(ctx, chosen)
    warnings = warnings + in_use_warnings
    if warnings:
        if not ctx.ui.confirm(f"{what} on {chosen.describe()}?", warning_lines(chosen, warnings), yes):
            ctx.log.info("not done: %s on %s (the user said no)", what, chosen.describe())
            raise FamiliarError("nothing was done")
    for holder in holders:
        if not ports.stop(holder):
            raise FamiliarError(f"the familiar monitor (PID {holder.pid}) did not stop: nothing was done")
        ctx.log.info("user action: familiar monitor of %s stopped", chosen.describe())
    for name in ctx.ui.take_port(chosen.port.device, yielding):
        ctx.log.info("user action: %s of %s waits for this", name, chosen.describe())


def identify(ctx, device, type_name=None, yes=False):
    """Read the identifier of the board on device with the read_id of its type, after a yes: it uses the port, and
    for most types it resets the board. (runner.Result, the port, the board type); the identifier itself is only
    in the output of read_id, never in a message or the log."""
    port = find_port(ctx, device)
    known = boards.board_of(port, boards.load())
    if port.link:  # its USB IDs are not those of the board
        type_name = type_name or known.type
    board_type = type_for(types(ctx), port, type_name)
    if not port.has_port:
        raise UsageError(f"the board on {port.device} has no serial port: its identifier is its USB serial number")
    if not board_type.read_id:
        hint = f"; read it by hand: {board_type.id_hint.replace('{port}', port.device)}" if board_type.id_hint else ""
        raise UsageError(f"type '{board_type.name}' has no read_id{hint}")
    step = [a.replace("{port}", port.device) for a in board_type.read_id]  # {port} is its only value
    who = f"board {known.name}" if known else port.describe()
    effect = ("The board resets: what runs on it stops, e.g. a test or a monitor." if board_type.read_id_resets
              else "The port is used for a moment: close other programs on it first, e.g. a monitor.")
    details = [f"familiar: this runs: {project.show(step)}", f"familiar: {effect}"]
    if not ctx.ui.confirm(f"Read the identifier of the {who}?", details, yes):
        ctx.log.info("identify not done: %s (the user said no)", who)
        raise FamiliarError("nothing was done")
    ctx.log.info("user action: read the identifier of the %s (%s)%s", who, board_type.name,
                 ", the board resets" if board_type.read_id_resets else "")
    with history.use(ctx, "identify", pick.Target(port, known, role_of(ctx, known.name) if known else None)) as outcome:
        result = runner.run([step], ctx.cwd, out=ctx.ui.output, stop=ctx.ui.stop, direct=ctx.ui.direct)
        outcome.update(result=result.status, exit_code=result.code)
    if result.status != "ok":
        ctx.log.info("identify: %s: %s, exit code %s", who, result.status, result.code)
    else:
        ctx.log.info("identify: %s: done", who)
    return result, port, board_type


def reset_of(ctx, chosen):
    """How to restart the board of a target: the reset of its board type ("rts" or a list of arguments)."""
    known = types(ctx)
    if chosen.board is not None and chosen.board.type in known:
        board_type = known[chosen.board.type]
    else:
        matching = boards.types_of(chosen.port, known)
        if len(matching) != 1:
            raise UsageError(f"--reset: no single board type for {chosen.describe()}, so familiar does not know "
                             "how to restart it; see: familiar board types")
        board_type = matching[0]
    if board_type.reset is None:
        raise UsageError(f"--reset: board type '{board_type.name}' has no reset, so familiar does not restart it "
                         '(reset = "rts" or a command in the type)')
    return board_type.reset
