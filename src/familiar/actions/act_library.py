# SPDX-License-Identifier: Apache-2.0
"""The library: your boards and modules, from every project your profiles know (read only).

Nobody keeps it by hand. The boards are those of the collection, with their roles in every profile. The modules are
the parts of the devices of the projects: of the configuration of every profile and of the project of this run. A
file of a project or of a profile that cannot be read is a problem to show; the rest of the library is there.
"""

from pathlib import Path

from ..boards import inventory
from ..common.errors import ConfigError, UsageError
from ..config import profiles, reading
from ..project import card as cards, loading
from . import act_history
from .act_project import _columns, _row


def _name(proj):
    return proj.card.name or proj.folder.name


def _project_file(settings):
    """The configuration of the project of a profile ([profile] of its file), or None when it names no project."""
    if settings.get("config"):
        return Path(settings["config"])
    if not settings.get("project"):
        return None
    folder = Path(settings["project"])
    if not folder.is_dir():
        raise ConfigError(f"{folder}: no such folder")
    return reading.find_project_file(folder)


def _read(ctx):
    """(profiles: [(name, its data, its project or None)], projects: each file once, problems)."""
    found, projects, problems = [], {}, []
    if ctx.project:
        projects[ctx.project_path.resolve()] = ctx.project
    for name in profiles.names():
        data, proj = {}, None
        try:
            data = profiles.load(name)
            if name == ctx.profile and ctx.project:
                proj = ctx.project
            path = _project_file(data.get("profile", {}))
            if path:
                key = path.resolve()
                if key not in projects:
                    projects[key] = loading.load(path, data.get("paths"))
                proj = proj or projects[key]
        except ConfigError as e:
            problems.append(f"profile {name}: {e}")
        found.append((name, data, proj))
    return found, list(projects.values()), problems


def _boards(ctx, found):
    collection = inventory.load()
    latest = act_history.latest(ctx, list(collection))
    rows = []
    for board in sorted(collection.values(), key=lambda b: b.name.casefold()):
        run, used = latest[board.name]
        rows.append({
            "name": board.name, "type": board.type, "note": board.note or None,
            "roles": [{"profile": name, "project": _name(proj) if proj else None, "role": data["roles"][board.name],
                       "extra_roles": list(data.get("extra_roles", {}).get(board.name, []))}
                      for name, data, proj in found if board.name in data.get("roles", {})],
            "last_run": run and {key: run[key] for key in ("time", "command", "variant", "result")},
            "last_used": used})
    return rows


def _modules(projects):
    """The parts of every project; AHT10 and aht10 are one module, as written first (as in familiar project)."""
    found = {}
    for proj in sorted(projects, key=lambda p: _name(p).casefold()):
        for device in proj.card.devices.values():
            for part in {part.casefold(): part for part in reversed(device.parts)}.values():
                module = found.setdefault(part.casefold(), {"name": part, "projects": {}})
                entry = module["projects"].setdefault(proj.path, {"project": _name(proj), "file": str(proj.path),
                                                                  "devices": []})
                entry["devices"].append(_row(device) | {
                    "docs_problem": cards.link_problem(proj.folder, device.docs) if device.docs else None})
    return [{"name": m["name"], "projects": list(m["projects"].values())}
            for _, m in sorted(found.items())]


def show(ctx):
    """familiar library: every board and every module."""
    found, projects, problems = _read(ctx)
    return {"boards": _boards(ctx, found), "modules": _modules(projects), "problems": problems}


def details(ctx, name):
    """familiar library NAME: one board (kind "board") or one module (kind "module"), as in show."""
    data = show(ctx)
    board = next((row for row in data["boards"] if row["name"] == name), None)
    module = next((row for row in data["modules"] if row["name"].casefold() == name.casefold()), None)
    if board is None and module is None:
        for problem in data["problems"]:  # it may be in a file that cannot be read
            ctx.ui.notice(f"warning: {problem}")
        raise UsageError(f"no board or module '{name}'; see: familiar library")
    if board and module:
        ctx.ui.notice(f"warning: there is a module '{name}' too; the board is shown")
    return {"kind": "board" if board else "module"} | (board or module) | {"problems": data["problems"]}


def role_text(row):
    return ", ".join([row["role"]] + [f"+{role}" for role in row["extra_roles"]])


def roles_text(board):
    """Where a board works: "Zephyr samples (sample, +spare)"; a profile without a project: "profile default (...)"."""
    return ", ".join(f"{row['project'] or 'profile ' + row['profile']} ({role_text(row)})" for row in board["roles"])


def projects_text(module):
    """Where a module is: "Imp Lab (headless, th1)"."""
    return ", ".join(f"{p['project']} ({', '.join(d['name'] for d in p['devices'])})" for p in module["projects"])


def rows(found, kind):
    """The boards or the modules of show (kind: its key) as (name, what is said of it in a list)."""
    if kind == "modules":
        return [(m["name"], projects_text(m)) for m in found]
    width = max((len(b["type"]) for b in found), default=0)
    return [(b["name"], f"{b['type']:<{width}}  {roles_text(b)}".rstrip()) for b in found]


def _problem_lines(data):
    return [""] + [f"warning: {problem}" for problem in data["problems"]] if data["problems"] else []


def lines(data):
    """The library as lines to read (the command line)."""
    shown = ["boards:"] + (_columns(rows(data["boards"], "boards")) or ["  none (familiar board add)"])
    shown += ["", "modules:"] + (_columns(rows(data["modules"], "modules"))
                                 or ["  none (parts of [[devices]] in the configuration of a project)"])
    return shown + _problem_lines(data)


def details_lines(data):
    """A board or a module as lines to read (the command line)."""
    if data["kind"] == "board":
        run = data["last_run"]
        shown = _columns([
            ("board", data["name"]), ("type", data["type"]), ("note", data["note"] or "-"),
            ("last used", act_history.time_text(data["last_used"]) if data["last_used"] else "-"),
            ("last run", f"{act_history.time_text(run['time'])}  {act_history.run_text(run)}" if run else "-")], "")
        shown += ["", "roles:"] + (_columns([
            (f"profile {row['profile']}", role_text(row) + (f"  ({row['project']})" if row["project"] else ""))
            for row in data["roles"]]) or ["  none (familiar board role)"])
        return shown + _problem_lines(data)
    shown = [f"module  {data['name']}"]
    for entry in data["projects"]:
        shown += ["", f"{entry['project']} ({entry['file']}):"]
        for device in entry["devices"]:
            shown += _columns([(device["name"], device["help"])])
            docs = device["docs"] and device["docs"] + (
                f" (warning: {device['docs_problem']})" if device["docs_problem"] else "")
            shown += _columns([(key, text) for key, text in (
                ("board", device["board"]), ("docs", docs), ("wiring", device["wiring"])) if text], "    ")
    return shown + _problem_lines(data)
