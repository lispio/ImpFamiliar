# SPDX-License-Identifier: Apache-2.0
"""familiar archive: the builds of the commands with archive_flash or archive_info, kept after every run
(familiar.archive), and what is kept where (familiar archive info)."""

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..archive import snapshot, store
from ..project import fill
from ..common import paths, runner
from ..common.errors import FamiliarError
from . import act_config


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


def start(ctx, planned):
    """A new build in the archive for a planned run, with build.log open in it."""
    proj = ctx.project
    variant = planned.variant
    role = variant.values.get("role") if variant else None
    top, _ = folder(ctx)
    where = store.builds_dir(top, proj.card.name or proj.folder.name, role, variant.name if variant else None)
    try:
        temp, name = snapshot.start(top, where)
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
    oldest of its role and variant over the limit; the user is told where it is. A build that cannot be written is
    said, not an error: the run itself has ended as it did."""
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
        ctx.ui.notice(f"the oldest builds of {build.where.parent.name}/{build.where.name} taken away "
                      f"(more than {store.LIMIT}): {', '.join(gone)}")
        ctx.log.info("archive: %d oldest build%s taken away", len(gone), "" if len(gone) == 1 else "s")
    return final


def info(ctx):
    """What is kept in the archive and where: the folder and where it comes from, the commands that keep their build
    with their two lists of files (as written in the file), the builds in current by role and variant, the limit."""
    proj = act_config.need_project(ctx)
    where, source = folder(ctx)
    name = proj.card.name or proj.folder.name
    problem_now = store.folder_problem(where)
    if source == "default" and problem_now == "does not exist":
        problem_now = None  # made with the first build
    return {
        "folder": str(where), "from": source, "problem": problem_now, "project": name,
        "current": str(where / store.project_name(name) / store.CURRENT), "limit": store.LIMIT,
        "commands": [{"name": c.name, "flash": list(c.archive_flash), "info": list(c.archive_info)}
                     for c in proj.commands.values() if keeps(c)],
        "builds": store.count(where, name),
    }


def info_lines(data):
    """The result of info as lines to read (the command line)."""
    lines = [f"archive folder: {data['folder']} (from {data['from']})"]
    if data["problem"]:
        lines.append(f"  it {data['problem']}: no build is kept until it is right (familiar config path archive)")
    lines.append(f"this project:   {data['current']}")
    lines.append(f"limit:          {data['limit']} builds of each role and variant; the oldest go")
    if not data["commands"]:
        lines.append("no command keeps its build: give one archive_flash or archive_info in the project configuration")
    for command in data["commands"]:
        lines.append(f"command {command['name']}:")
        lines += [f"  files/  {f}" for f in command["flash"]] + [f"  config/ {f}" for f in command["info"]]
    total = sum(r["builds"] for r in data["builds"])
    lines.append(f"builds kept:    {total}")
    lines += [f"  {r['role']}/{r['variant']}  {r['builds']}" for r in data["builds"]]
    return lines
