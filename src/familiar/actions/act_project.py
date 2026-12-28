# SPDX-License-Identifier: Apache-2.0
"""The card of the project: what its configuration says of it, with what familiar knows already (read only)."""

from ..common.errors import FamiliarError, UsageError
from ..config import trust
from ..project import card as cards
from . import act_role
from .act_config import need_project
from .act_run import grouped


def parts(devices):
    """Every part with the devices it is in: [{"name", "devices"}]. Nobody keeps this list: it comes from the devices.
    AHT10 and aht10 are one part, as written first."""
    found = {}
    for device in devices:
        for part in device.parts:
            row = found.setdefault(part.casefold(), {"name": part, "devices": []})
            if device.name not in row["devices"]:
                row["devices"].append(device.name)
    return sorted(found.values(), key=lambda row: row["name"].casefold())


def _row(device):
    return {"name": device.name, "help": device.help or None, "group": device.group, "board": device.board or None,
            "parts": list(device.parts), "docs": device.docs, "wiring": device.wiring}


def show(ctx):
    """familiar project: the whole card, without the text of the notes and of the wiring."""
    proj = need_project(ctx)
    card = proj.card
    return {
        "name": card.name or proj.folder.name,
        "help": card.help or None,
        "file": str(proj.path),
        "trusted": trust.is_trusted(ctx.profile, proj.path),
        "workdir": str(proj.workdir),
        "paths": {name: {"path": str(folder), "from": proj.paths_from[name]} for name, folder in proj.paths.items()},
        "commands": len(proj.commands),
        "variants": {name: len(variants) for name, variants in proj.variants.items()},
        "devices": [_row(device) for device in card.devices.values()],
        "parts": parts(card.devices.values()),
        "types": [{"name": t.name, "help": t.help or None} for t in proj.types.values()],
        "roles": act_role.roles(ctx),
        "docs": [{"name": name, "link": link} for name, link in card.docs],
        "notes": card.notes,
        "problems": cards.problems(proj),
    }


def _read(folder, name, limit):
    lines, more, problem = cards.read(folder, name, limit)
    return {"file": name, "lines": lines, "more": more, "problem": problem}


def device(ctx, name):
    """familiar project DEVICE: one device; wiring: None, or its file with its lines."""
    proj = need_project(ctx)
    devices = proj.card.devices
    if name not in devices:
        known = ", ".join(devices) or "none, [[devices]] in the configuration of the project"
        raise UsageError(f"no device '{name}' (devices: {known})")
    found = devices[name]
    drawing = _read(cards.wiring_folder(proj), found.wiring, cards.WIRING_LINES) if found.wiring else None
    return _row(found) | {"wiring": drawing,
                          "docs_problem": cards.link_problem(proj.folder, found.docs) if found.docs else None}


def notes(ctx):
    """familiar project --notes: the file of the notes with its lines."""
    proj = need_project(ctx)
    if not proj.card.notes:
        raise UsageError('the project has no notes: notes = "doc/notes.txt" in [project] of its configuration')
    data = _read(proj.folder, proj.card.notes, cards.NOTES_LINES)
    if data["problem"]:
        raise FamiliarError(f"notes: {data['problem']}")
    return data


def text_lines(data):
    """The lines of a file of the card (notes, wiring), and that there is more."""
    if data["problem"]:
        return [f"warning: {data['problem']}"]
    return data["lines"] + ([f"... only the first {len(data['lines'])} lines are shown; the rest: {data['file']}"]
                            if data["more"] else [])


def _columns(rows, indent="  "):
    width = max((len(name) for name, _ in rows), default=0)
    return [f"{indent}{name:<{width}}  {text or ''}".rstrip() for name, text in rows]


def lines(data):
    """The card as lines to read (the command line)."""
    count = sum(data["variants"].values())
    shown = [data["name"] + (f": {data['help']}" if data["help"] else ""), ""]
    shown += _columns([
        ("file", data["file"]), ("trusted", "yes" if data["trusted"] else "no (familiar config trust)"),
        ("workdir", data["workdir"])] + [(f"path {name}", entry["path"]) for name, entry in data["paths"].items()] + [
        ("commands", f"{data['commands']}, variants: {count} (familiar run)"),
        ("board types", ", ".join(t["name"] for t in data["types"]) or "none"),
        ("roles", ", ".join(r["name"] for r in data["roles"]) or "none")], "")
    for group, rows in grouped(data["devices"]):
        shown += ["", f"devices: {group}" if group else "devices:"] + _columns([(r["name"], r["help"]) for r in rows])
    if data["parts"]:
        shown += ["", "parts:"] + _columns([(p["name"], ", ".join(p["devices"])) for p in data["parts"]])
    if data["docs"]:
        shown += ["", "docs:"] + _columns([(d["name"], d["link"]) for d in data["docs"]])
    if data["notes"]:
        shown += ["", f"notes: {data['notes']} (familiar project --notes)"]
    if data["problems"]:
        shown += [""] + [f"warning: {problem}" for problem in data["problems"]]
    return shown


def device_lines(data):
    """A device as lines to read (the command line)."""
    docs = data["docs"] and data["docs"] + (f" (warning: {data['docs_problem']})" if data["docs_problem"] else "")
    shown = _columns([("device", data["name"]), ("help", data["help"] or "-"), ("group", data["group"] or "-"),
                      ("board", data["board"] or "-"), ("docs", docs or "-")], "")
    if data["parts"]:
        shown += ["", "parts:"] + [f"  {part}" for part in data["parts"]]
    if data["wiring"]:
        shown += ["", f"wiring ({data['wiring']['file']}):", ""] + text_lines(data["wiring"])
    return shown
