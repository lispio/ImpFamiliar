# SPDX-License-Identifier: Apache-2.0
"""familiar archive: the builds of the commands with archive_flash or archive_info, kept after every run
(familiar.archive), what is kept where (familiar archive info) and the builds kept (familiar archive list)."""

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..archive import snapshot, store
from ..project import fill, model
from ..common import paths, runner
from ..common.errors import FamiliarError, UsageError
from ..config import reading
from . import act_config, act_output


def folder(ctx):
    """(the folder of the archive, where it comes from: "user config" or "default")."""
    if ctx.archive_folder is not None:
        return ctx.archive_folder, "user config"
    return store.default_folder(), "default"


def keeps(command):
    """The command keeps its build in the archive: it has archive_flash or archive_info."""
    return bool(command.archive_flash or command.archive_info)


def _where_from(source):
    return "set with familiar config path archive; --clear: the default" if source == "user config" else "the default"


def problem(ctx):
    """Why no build can be kept now, as one line with the folder and where it comes from; None: it can be. The
    default folder is made here when it is not there yet."""
    where, source = folder(ctx)
    if source == "default":
        try:
            paths.private_dir(where)
        except OSError as e:
            return f"the archive folder {where} cannot be made: {e.strerror} ({_where_from(source)})"
    found = store.folder_problem(where)
    return f"the archive folder {where} {found} ({_where_from(source)})" if found else None


def check(ctx, label, yes=False):
    """Before a command that keeps its build runs: the folder of the archive must be right; one that is not is said,
    and the user is asked to build without the archive (a no: nothing is done). Whether the build is kept."""
    found = problem(ctx)
    if found is None:
        return True
    ctx.log.warning("archive: the folder cannot be used")
    ctx.log.debug("archive: %s", found)
    if not ctx.ui.confirm(f"Run {label} without keeping its build in the archive?", [f"familiar: {found}"], yes):
        ctx.log.info("not done: %s (no archive, the user said no)", label)
        raise FamiliarError("nothing was done")
    ctx.log.info("archive: %s runs without the archive (the user said yes)", label)
    return False


@dataclass
class Build:
    """One build being kept: its folder, not whole yet, and what goes to build.json."""

    where: Path  # the folder of its role and variant
    temp: Path
    name: str
    started: datetime
    began: float  # time.monotonic() at the start
    log: object  # build.log, open


def prefix(proj, command, variant):
    """The start of the ID of a build: its variant; SET.VARIANT when the project has a variant of that name in
    several sets; no-variant for a command without one. With the folder of its role and variant, the ID is never
    the one of another build of the project."""
    if variant is None:
        return store.NO_VARIANT
    sets = sum(variant.name in found for found in proj.variants.values())
    return f"{command.variant}.{variant.name}" if sets > 1 else variant.name


def start(ctx, planned):
    """A new build in the archive for a planned run, with build.log open in it."""
    proj = ctx.project
    variant = planned.variant
    role = variant.values.get("role") if variant else None
    top, _ = folder(ctx)
    where = store.builds_dir(top, proj.card.name or proj.folder.name, role, variant.name if variant else None)
    try:
        temp, name = snapshot.start(top, where, prefix(proj, planned.command, variant))
    except OSError as e:
        raise FamiliarError(f"the archive folder {top}: the build cannot be written there ({e.strerror}); "
                            "nothing was done") from None
    log = runner.open_save_file(temp / "build.log")
    return Build(where, temp, name, datetime.now().astimezone(), time.monotonic(), log)


class Both:
    """The output of a run to the file of --save and to build.log (the runner only writes and flushes)."""

    def __init__(self, *files):
        self.files = files

    def write(self, data):
        for f in self.files:
            f.write(data)

    def flush(self):
        for f in self.files:
            f.flush()


def output(save_file, build):
    """Where the runner saves the output: the file of --save, build.log, both, or None."""
    if build is None:
        return save_file
    return build.log if save_file is None else Both(save_file, build.log)


def _record(ctx, planned, build, result):
    """What goes to build.json, without the files and the size."""
    proj, command, variant = ctx.project, planned.command, planned.variant
    return {
        "schema": snapshot.SCHEMA,
        "id": build.name,
        "time": build.started.isoformat(timespec="seconds"),
        "ended": datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration_s": round(time.monotonic() - build.began, 1),
        "result": result.status if result else "error",
        "exit_code": result.code if result else None,
        "project": proj.card.name or proj.folder.name,
        "project_file_sha256": snapshot.sha256(proj.path),
        "familiar": __version__,
        "command": command.name,
        "variant": variant.name if variant else None,
        "variant_values": dict(variant.values) if variant else {},
        "role": variant.values.get("role") if variant else None,
        "tag": snapshot.TAG,
        "steps": _steps(planned),
    }


def _steps(planned):
    """The steps as run, with the arguments after --; never with an identifier: on a board only the steps for a
    person to read ({probe}), and none when a step of a pipeline has not made them."""
    if planned.shown is not None:
        return planned.shown
    return planned.steps if planned.target is None else None


def finish(ctx, planned, build, result):
    """Make the build whole after its run (result: runner.Result, None: it could not be started), and take away the
    oldest of its role and variant in current over the limit; the user is told where it is. A build that cannot be
    written is said, not an error: the run itself has ended as it did."""
    build.log.close()
    flash, info = fill.archive_paths(ctx.project, planned.command, planned.variant)
    try:
        record = _record(ctx, planned, build, result)
        final = snapshot.finish(build.temp, build.name, record, flash, info)
        gone = store.trim(build.where, store.LIMIT)
    except OSError as e:
        ctx.ui.notice(f"{planned.label}: the build could not be kept in the archive: {e.strerror}")
        ctx.log.warning("archive: %s not kept (%s)", planned.label, e.strerror)
        return None
    ctx.ui.notice(f"{planned.label}: kept in the archive: {final}")
    ctx.log.info("archive: %s kept, %s", planned.label, record["result"])
    ctx.log.debug("archive: %s", final)
    if gone:
        ctx.ui.notice(f"the oldest builds of {build.where.parent.name}/{build.where.name} taken away from current "
                      f"(more than {store.LIMIT}): {', '.join(gone)}")
        ctx.log.info("archive: %d oldest build%s taken away", len(gone), "" if len(gone) == 1 else "s")
    return final


LATEST = "latest"  # in place of an ID: the newest build that fits the command


@dataclass(frozen=True)
class Kept:
    """A build of the archive chosen to be flashed: its ID, its folder, its build.json, the copy of the file of the
    needs of the command, and what the user must know before (it failed, the copy is not the file that was kept)."""

    id: str
    path: Path
    record: dict
    file: Path
    warnings: tuple


def _copy_of(record, name):
    """The entry of build.json for the copy of the file called name (as the command needs it), or None."""
    return next((f for f in record.get("flash", []) if isinstance(f, dict) and not f.get("missing")
                 and Path(str(f.get("path", ""))).name == name and isinstance(f.get("name"), str)
                 and f["name"] not in ("", ".", "..") and Path(f["name"]).name == f["name"]), None)


def _fits(proj, command, record):
    """Whether a build is of a variant of the command (or both have none)."""
    variant = record.get("variant")
    if command.variant is None:
        return variant is None
    return isinstance(variant, str) and variant in proj.variants[command.variant]


def _needed_name(proj, command, record):
    variant = proj.variants[command.variant][record["variant"]] if command.variant else None
    return fill.needs_path(proj, command, variant).name


def _latest(proj, command, where, name, variant):
    """The newest build of each role and variant that fits the command and holds its file: [(ID, folder, record)]."""
    found = []
    for _, group, place in store.groups(where, name):
        if variant is not None and group != variant:
            continue
        for build in reversed(store.builds(place)):
            record = store.record(place / build)
            if record and _fits(proj, command, record) and _copy_of(record, _needed_name(proj, command, record)):
                found.append((build, place / build, record))
                break
    return found


def choose(ctx, ident, command_name, variant=None):
    """The build to flash with a command (Kept): the one of this ID, or the newest that fits (LATEST); variant: only
    of this variant, needed when several fit. The command must have needs and use {file}; the build must be of a
    variant of it and hold the copy of its file. A build that did not end ok, or a copy whose SHA-256 is not the one
    in build.json, is a warning: the user decides."""
    proj = act_config.need_project(ctx)
    command = act_output.command_of(proj, command_name)
    if not flashes(command):
        raise UsageError(f"command '{command.name}' cannot flash from the archive: it needs needs = \"...\" and "
                         f"{{file}} in its steps (familiar archive info)")
    if variant is not None:
        fill.choose_variant(proj, command, variant)  # one of its variants, or an error that says so
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    if ident == LATEST:
        found = _latest(proj, command, where, name, variant)
        if not found:
            raise UsageError(f"no build in current fits '{command.name}'; see: familiar archive list")
    else:
        found = [(ident, path, store.record(path)) for _, group, path in store.find(where, name, ident)
                 if variant is None or group == variant]
        if not found:
            raise UsageError(f"no build {ident} in current; see: familiar archive list")
    if len(found) > 1:
        variants = ", ".join(sorted({str(r.get("variant")) for _, _, r in found if r}))
        raise UsageError(f"several builds fit ({variants}): give the variant")
    build, path, record = found[0]
    if record is None:
        raise UsageError(f"build {build}: its build.json cannot be read")
    if not _fits(proj, command, record):
        raise UsageError(f"build {build} is of {record.get('command')} {record.get('variant') or '(no variant)'}, not "
                         f"of a variant of '{command.name}'")
    needed = _needed_name(proj, command, record)
    entry = _copy_of(record, needed)
    copy = path / "files" / entry["name"] if entry else None
    if copy is None or not copy.is_file():
        kept_files = ", ".join(sorted(p.name for p in (path / "files").glob("*"))) or "none"
        raise UsageError(f"build {build} has no {needed} (its files: {kept_files})")
    warnings = []
    if record.get("result") != "ok":
        warnings.append(f"WARNING: build {build} ended {record.get('result')}: what it left may not work")
    if snapshot.sha256(copy) != entry.get("sha256"):
        warnings.append(f"WARNING: {needed} in the archive is not the file that was kept: its SHA-256 is not the "
                        "one in build.json (the copy is damaged or was changed)")
    return Kept(build, path, record, copy, tuple(warnings))


def info(ctx):
    """What is kept in the archive and where: the folder and where it comes from, the folders of the project and of
    its current with their size (bytes), the limit of current, the commands that keep their build with their two
    lists of files (as written in the file), the builds in current by role and variant."""
    proj = act_config.need_project(ctx)
    where, source = folder(ctx)
    name = proj.card.name or proj.folder.name
    problem_now = store.folder_problem(where)
    if source == "default" and problem_now == "does not exist":
        problem_now = None  # made with the first build
    project_folder, current = store.project_dir(where, name), store.current_dir(where, name)
    text = _text(proj.path)
    folder_source = None
    if source == "user config":
        folder_source = _source(ctx.user_path, reading.find_line(_text(ctx.user_path), "archive", "folder"))

    def of(command):
        return _source(proj.path, reading.entry_line(text, "commands", command.name))

    return {
        "folder": str(where), "from": source, "source": folder_source, "problem": problem_now,
        "size": paths.size(where),
        "project": name, "project_folder": str(project_folder), "project_size": paths.size(project_folder),
        "current": {"folder": str(current), "limit": store.LIMIT, "size": paths.size(current),
                    "builds": store.count(where, name)},
        "commands": [{"name": c.name, "flash": list(c.archive_flash), "info": list(c.archive_info), "source": of(c)}
                     for c in proj.commands.values() if keeps(c)],
        "flash_commands": [{"name": c.name, "needs": c.needs, "source": of(c)}
                           for c in proj.commands.values() if flashes(c)],
    }


def flashes(command):
    """The command can flash a build of the archive: it has needs and gives {file} to what it runs."""
    return command.needs is not None and fill.uses(command, model.FILE)


def _text(path):
    """The text of a configuration file, "" when it cannot be read (then no line is found)."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _source(path, line):
    """Where an entry is written: {file, line}, without the line when it is not found."""
    return {"file": str(path)} | ({"line": line} if line else {})


def _source_text(source):
    """ "familiar.toml:142", or "familiar.toml" without a line."""
    name = Path(source["file"]).name
    return f"{name}:{source['line']}" if "line" in source else name


def info_lines(data):
    """The result of info as lines to read (the command line)."""
    mib, current = act_output.mib, data["current"]
    shown_from = _source_text(data["source"]) if data["source"] else data["from"]
    lines = [f"archive folder: {data['folder']} (from {shown_from}), {mib(data['size'])}"]
    if data["problem"]:
        lines.append(f"  it {data['problem']}: no build is kept until it is right (familiar config path archive)")
    lines.append(f"this project:   {data['project_folder']}, {mib(data['project_size'])}")
    lines.append(f"current:        {current['folder']}, {mib(current['size'])}")
    lines.append(f"  the last {current['limit']} builds of each role and variant; the oldest go")
    if not data["commands"]:
        lines.append("no command keeps its build: give one archive_flash or archive_info in the project configuration")
    for command in data["commands"]:
        lines.append(f"command {command['name']} ({_source_text(command['source'])}):")
        lines += [f"  files/  {f}" for f in command["flash"]] + [f"  config/ {f}" for f in command["info"]]
    if data["flash_commands"]:
        lines.append("flash from the archive (familiar archive flash ID|latest COMMAND):")
        lines += [f"  {c['name']} ({_source_text(c['source'])}): its {{file}} is the copy of {c['needs']}"
                  for c in data["flash_commands"]]
    else:
        lines.append("no command flashes from the archive: give one needs and {file} in its steps")
    lines.append(f"builds in current: {sum(r['builds'] for r in current['builds'])}")
    lines += [f"  {r['role']}/{r['variant']}  {r['builds']}  {mib(r['size'])}" for r in current["builds"]]
    return lines


def _build_row(role, variant, path):
    """One build in current as a row; time, command and result are None when its build.json cannot be read."""
    found = store.record(path) or {}
    when, command, result, tag = (found.get(key) for key in ("time", "command", "result", "tag"))
    try:
        when = datetime.fromisoformat(when).strftime("%Y-%m-%d %H:%M:%S") if isinstance(when, str) else None
    except ValueError:
        when = None
    if not (when and isinstance(command, str) and isinstance(result, str)):
        when = command = result = tag = None
    elif not isinstance(tag, str):
        tag = None
    return {"role": role, "variant": variant, "id": path.name, "time": when, "command": command, "result": result,
            "tag": tag, "size": paths.size(path), "path": path}


def list_all(ctx):
    """The builds of the project in current: a row for each (role, variant, id, time, command, result, tag, size in
    bytes, path), by role and variant as their folders go, the newest first in each."""
    proj = act_config.need_project(ctx)
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    return [_build_row(role, variant, place / build) for role, variant, place in store.groups(where, name)
            for build in reversed(store.builds(place))]


def list_lines(rows):
    """The result of list_all as lines to read (the command line): a heading for each role and variant."""
    if not rows:
        return ["no builds in current (a command keeps its build with archive_flash or archive_info)"]
    by_group = {}
    for row in rows:
        by_group.setdefault((row["role"], row["variant"]), []).append(row)
    widths = {key: max(len(r[key] or "") for r in rows) for key in ("id", "command", "result", "tag")}
    lines = []
    for (role, variant), found in by_group.items():
        lines.append(f"{role}/{variant} ({len(found)}, {act_output.mib(sum(r['size'] for r in found))}):")
        for r in found:
            if r["time"] is None:
                lines.append(f"  {r['id']:<{widths['id']}}  build.json unreadable  {act_output.mib(r['size'])}")
            else:
                cells = [f"{r[key] or '-':<{widths[key]}}" for key in ("id", "command", "result", "tag")]
                lines.append(f"  {'  '.join(cells)}  {act_output.mib(r['size'])}")
    return lines
