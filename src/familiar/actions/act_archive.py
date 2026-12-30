# SPDX-License-Identifier: Apache-2.0
"""familiar archive: the builds of the commands with archive_flash or archive_info, kept after every run
(familiar.archive), what is kept where (familiar archive info), the builds kept (familiar archive list), a build
flashed (familiar archive flash; the commands that can flash one), builds copied to the archive (familiar archive
add) and removed (familiar archive remove), the tag of a build changed (familiar archive tag)."""

import fnmatch
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..archive import snapshot, store, tags, transfer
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


def check(ctx, label, yes=False, what="its build"):
    """Before a command that keeps its build runs (or a pipeline: what = "it"): the folder of the archive must be
    right; one that is not is said, and the user is asked to run without the archive (a no: nothing is done).
    Whether it is kept."""
    found = problem(ctx)
    if found is None:
        return True
    ctx.log.warning("archive: the folder cannot be used")
    ctx.log.debug("archive: %s", found)
    if not ctx.ui.confirm(f"Run {label} without keeping {what} in the archive?", [f"familiar: {found}"], yes):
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
    in_run: bool = False  # in the folder of a run of a pipeline: kept with it, not over the limit of current


def prefix(proj, command, variant):
    """The start of the ID of a build: its variant; SET.VARIANT when the project has a variant of that name in
    several sets; no-variant for a command without one. With the folder of its role and variant, the ID is never
    the one of another build of the project."""
    if variant is None:
        return store.NO_VARIANT
    sets = sum(variant.name in found for found in proj.variants.values())
    return f"{command.variant}.{variant.name}" if sets > 1 else variant.name


def start(ctx, planned, under=None):
    """A new build in the archive for a planned run, with build.log open in it; under: the folder of the run of a
    pipeline it is a step of (its builds are in it)."""
    proj = ctx.project
    variant = planned.variant
    role, variant_name = (variant.values.get("role"), variant.name) if variant else (None, None)
    top, _ = folder(ctx)
    project = proj.card.name or proj.folder.name
    where = (store.run_builds_dir(under, role, variant_name) if under is not None
             else store.builds_dir(top, project, role, variant_name))
    group = (role or store.NO_ROLE, variant_name or store.NO_VARIANT)
    others = [place for part in store.PARTS for found_role, found_variant, place in
              store.groups(top, project, part, runs=True) if (found_role, found_variant) == group and place != where]
    try:
        temp, name = snapshot.start(top, where, prefix(proj, planned.command, variant), others)
    except OSError as e:
        raise FamiliarError(f"the archive folder {top}: the build cannot be written there ({e.strerror}); "
                            "nothing was done") from None
    log = runner.open_save_file(temp / "build.log")
    return Build(where, temp, name, datetime.now().astimezone(), time.monotonic(), log, under is not None)


def output(save_file, build, log=None):
    """Where the runner saves the output: the file of --save, build.log, the log of a step of a pipeline, those
    there are, or None."""
    return runner.both(save_file, build.log if build else None, log)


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
        "tag": planned.tag,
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
    oldest of its role and variant in current over the limit; the user is told where it is. A build of a run of a
    pipeline stays with its run: no limit, and its folder is said at the end of the run. A build that cannot be
    written is said, not an error: the run itself has ended as it did."""
    build.log.close()
    flash, info = fill.archive_paths(ctx.project, planned.command, planned.variant)
    try:
        record = _record(ctx, planned, build, result)
        final = snapshot.finish(build.temp, build.name, record, flash, info)
    except OSError as e:
        ctx.ui.notice(f"{planned.label}: the build could not be kept in the archive: {e.strerror}")
        ctx.log.warning("archive: %s not kept (%s)", planned.label, e.strerror)
        return None
    tagged = f" (tag {planned.tag})" if planned.tag else ""
    if build.in_run:  # its run is not whole yet: the folder is said at its end
        ctx.ui.notice(f"{planned.label}: kept with the run of the pipeline{tagged}: build {build.name}")
        ctx.log.info("archive: %s kept with the run, %s%s", planned.label, record["result"], tagged)
        return final
    ctx.ui.notice(f"{planned.label}: kept in the archive{tagged}: {final}")
    ctx.log.info("archive: %s kept, %s%s", planned.label, record["result"], tagged)
    ctx.log.debug("archive: %s", final)
    pattern = keep_pattern(ctx.project, planned.tag)
    if pattern and record["result"] == "ok":
        _keep_for_good(ctx, build.where.parent.name, build.where.name, final, planned.tag, pattern)
    try:
        gone = store.trim(build.where, store.LIMIT)
    except store.ArchiveError as e:
        ctx.ui.notice(f"the oldest builds of {build.where.parent.name}/{build.where.name} could not be taken away "
                      f"from current: {e}")
        ctx.log.warning("archive: the oldest builds not taken away")
        return final
    if gone:
        top, _ = folder(ctx)
        name = ctx.project.card.name or ctx.project.folder.name
        kept_for_good = store.builds_dir(top, name, build.where.parent.name, build.where.name, store.ARCHIVE)
        shown = [f"{g} (it is in the archive)" if (kept_for_good / g).is_dir() else g for g in gone]
        ctx.ui.notice(f"the oldest builds of {build.where.parent.name}/{build.where.name} taken away from current "
                      f"(more than {store.LIMIT}): {', '.join(shown)}")
        ctx.log.info("archive: %d oldest build%s taken away", len(gone), "" if len(gone) == 1 else "s")
    return final


def keep_pattern(proj, tag):
    """The first pattern of [archive] keep the tag matches (* and ?, as in file names), or None: a build ok of a tag
    that matches goes to the archive by itself."""
    if not tag:
        return None
    return next((p for p in proj.keep if fnmatch.fnmatchcase(tag, p)), None)


def _keep_for_good(ctx, role, variant, path, tag, pattern):
    """Copy a build to the archive by itself, as familiar archive add does (checked; a copy that is not the file
    kept is asked about); one that cannot be copied is said, not an error: the build is in current all the same."""
    ctx.log.info("archive: %s: its tag matches [archive] keep", path.name)
    try:
        add(ctx, [dict(_row(role, variant, path), damaged=transfer.damaged(path))])
    except FamiliarError as e:
        ctx.ui.notice(f"{path.name}: not kept in the archive for good (tag {tag} matches [archive] keep): {e}")
        return
    ctx.ui.notice(f"{path.name}: kept in the archive for good (tag {tag} matches [archive] keep {pattern})")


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


def _latest(proj, command, where, name, variant, tag=None):
    """The newest build of each role and variant that fits the command and holds its file: [(ID, folder, record)].
    Without tag only in current; with it, the builds of that tag in either part, a build in both once (current)."""
    by_group = {}
    for part in (store.PARTS if tag else (store.CURRENT,)):
        for role, group, place in store.groups(where, name, part, runs=True):
            if variant is None or group == variant:
                for build in store.builds(place):
                    by_group.setdefault((role, group), {}).setdefault(build, place / build)
    found = []
    for builds in by_group.values():
        for build in sorted(builds, key=store.order, reverse=True):
            record = store.record(builds[build])
            if (record and (tag is None or record.get("tag") == tag) and _fits(proj, command, record)
                    and _copy_of(record, _needed_name(proj, command, record))):
                found.append((build, builds[build], record))
                break
    return found


def _tag_filter(tag):
    """The tag a build is chosen by ("" and None: none); one with a control character is refused (it is shown)."""
    if tag:
        tags.check(tag)
    return tag or None


def choose(ctx, ident, command_name, variant=None, tag=None):
    """The build to flash with a command (Kept): the one of this ID, or the newest that fits (LATEST); variant: only
    of this variant, needed when several fit; tag: with LATEST, the newest of this tag in current or the archive.
    The command must have needs and use {file}; the build must be of a variant of it and hold the copy of its file.
    A build that did not end ok, or a copy whose SHA-256 is not the one in build.json, is a warning: the user
    decides."""
    proj = act_config.need_project(ctx)
    command = act_output.command_of(proj, command_name)
    if not flashes(command):
        raise UsageError(f"command '{command.name}' cannot flash from the archive: it needs needs = \"...\" and "
                         f"{{file}} in its steps (familiar archive info)")
    tag = _tag_filter(tag)
    if tag and ident != LATEST:
        raise UsageError(f"--tag goes with latest: familiar archive flash latest {command.name} --tag {tag}")
    if variant is not None:
        fill.choose_variant(proj, command, variant)  # one of its variants, or an error that says so
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    if ident == LATEST:
        found = _latest(proj, command, where, name, variant, tag)
        if not found and tag:
            raise UsageError(f"no build tagged {tag} in current or in the archive fits '{command.name}'; see: "
                             f"familiar archive list --tag {tag} (--archived)")
        if not found:
            raise UsageError(f"no build in current fits '{command.name}'; see: familiar archive list")
    else:
        found = []
        for part in store.PARTS:  # current first; a copy in the archive has the same ID
            found = [(ident, path, store.record(path)) for _, group, path in store.find(where, name, ident, part)
                     if variant is None or group == variant]
            if found:
                break
        if not found:
            raise UsageError(f"no build {ident} in current or in the archive; see: familiar archive list "
                             "(--archived)")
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


def _row(role, variant, path):
    """A build to copy or remove, as a row: id, kind "build", role, variant, pipeline None, run (the ID of the run of
    a pipeline it is in, or None), result (None: build.json cannot be read), size in bytes, path."""
    result = (store.record(path) or {}).get("result")
    run = store.run_of(path)
    return {"id": path.name, "kind": "build", "role": role, "variant": variant, "pipeline": None,
            "run": run.name if run else None, "result": result if isinstance(result, str) else None,
            "size": paths.size(path), "path": path}


def _run_row(pipeline, path):
    """A run of a pipeline to copy or remove, as a row of the same keys as _row: kind "run", pipeline; role, variant
    and run None; result: of run.json."""
    result = (store.run_record(path) or {}).get("result")
    return {"id": path.name, "kind": "run", "role": None, "variant": None, "pipeline": pipeline, "run": None,
            "result": result if isinstance(result, str) else None, "size": paths.size(path), "path": path}


def _lookup(where, name, ident, part):
    """What ident is in a part: [a row of _row or _run_row]; [] when it is not there. The same ID for a build and a
    run (a set of variants called run) is an error that shows both."""
    builds = [_row(role, variant, path) for role, variant, path in store.find(where, name, ident, part)]
    runs = [_run_row(pipeline, path) for pipeline, path in store.find_run(where, name, ident, part)]
    if builds and runs:
        raise UsageError(f"{ident} is a build ({builds[0]['path']}) and a run of a pipeline ({runs[0]['path']}): "
                         "rename the folder of one of them")
    return builds or runs


def _missing(ident, part):
    """The error of an ID that is not in a part, with where to look."""
    archived = part == store.ARCHIVE
    if ident.startswith(store.RUN_PREFIX):
        return UsageError(f"no run {ident} in {part_text(archived)}; see: familiar archive list --runs"
                          f"{' --archived' if archived else ''}")
    return UsageError(f"no build {ident} in {part_text(archived)}; see: familiar archive list"
                      f"{' --archived' if archived else ''}")


def _damaged(row):
    """The copies in a build, or in the builds of a run (BUILD/NAME), that are not what build.json says."""
    if row["kind"] == "build":
        return transfer.damaged(row["path"])
    return [f"{build.name}/{found}" for build in store.run_builds(row["path"]) for found in transfer.damaged(build)]


def count_text(rows):
    """How many builds and runs the rows are: "2 build(s)", "1 run(s)", "2 build(s) and 1 run(s)"."""
    runs = sum(r["kind"] == "run" for r in rows)
    builds = len(rows) - runs
    parts = ([f"{builds} build(s)"] if builds or not runs else []) + ([f"{runs} run(s)"] if runs else [])
    return " and ".join(parts)


def plan_add(ctx, idents, tag=None):
    """The builds and runs of pipelines of current to copy to the archive (rows of _row and _run_row, with damaged:
    the names of their copies that are not what build.json says): those of idents, or (tag) every one of that tag.
    One that is in the archive already is said and left out; an ID that is not in current, or a build of a run (it
    goes with its run), is an error, and then nothing is copied."""
    proj = act_config.need_project(ctx)
    tag = _tag_filter(tag)
    if idents and tag:
        raise UsageError("give the IDs of builds or --tag, not both")
    if not idents and not tag:
        raise UsageError("give the ID of a build, or --tag TAG; see: familiar archive list")
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    if tag:
        idents = ([r["id"] for r in list_all(ctx, tag=tag) if r["run"] is None]
                  + [r["id"] for r in list_runs(ctx, tag=tag)])
        if not idents:
            raise UsageError(f"no build tagged {tag} in current; see: familiar archive list --tag {tag}")
    rows = []
    for ident in dict.fromkeys(idents):  # each once, in the order given
        found = _lookup(where, name, ident, store.CURRENT)
        if not found:
            raise _missing(ident, store.CURRENT)
        row = found[0]
        if row["run"]:
            raise UsageError(f"{ident} is a build of the run {row['run']}: it goes to the archive with it: "
                             f"familiar archive add {row['run']}")
        if _lookup(where, name, ident, store.ARCHIVE):
            ctx.ui.notice(f"{ident}: in the archive already, nothing to copy")
            continue
        rows.append(dict(row, damaged=_damaged(row)))
    return rows


def free(ctx):
    """The free bytes on the disk of the folder of the archive (None: it cannot be read)."""
    return paths.free(folder(ctx)[0])


def space(ctx):
    """The bytes current and the archive of this project take, and the free bytes on the disk of the archive (None:
    they cannot be read): {current, archive, free}, for the window Builds of the TUI."""
    proj = act_config.need_project(ctx)
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    return {"current": paths.size(store.current_dir(where, name)),
            "archive": paths.size(store.archive_dir(where, name)), "free": paths.free(where)}


def add_warnings(rows, free_now=None):
    """What the user must know before the builds are copied: copies in current that are not the files kept, and a
    copy that is larger than the free space of the disk of the archive (free_now, bytes; None: not known)."""
    def one(names):
        if len(names) == 1:
            return f"{names[0]} in current is not the file that was kept"
        return f"{', '.join(names)} in current are not the files that were kept"

    found = [f"WARNING: {r['id']}: {one(r['damaged'])}: the SHA-256 is not the one in build.json (damaged or "
             "changed)" for r in rows if r["damaged"]]
    total = sum(r["size"] for r in rows)
    if free_now is not None and total > free_now:
        found.append(f"WARNING: the copy takes {act_output.mib(total)}, the disk of the archive has "
                     f"{act_output.gib(free_now)} free: it may stop half way")
    return found


def build_lines(rows):
    """The rows of plan_add or plan_remove as lines to read: ID, role/variant (a run: pipeline NAME), result, size;
    a build of a run: the run at the end."""
    width = max((len(r["id"]) for r in rows), default=0)

    def line(r):
        where = f"pipeline {r['pipeline']}" if r["kind"] == "run" else f"{r['role']}/{r['variant']}"
        unreadable = "run.json unreadable" if r["kind"] == "run" else "build.json unreadable"
        run = f"  run {r['run']}" if r["run"] else ""
        return f"  {r['id']:<{width}}  {where}  {r['result'] or unreadable}  {act_output.mib(r['size'])}{run}"

    return [line(r) for r in rows]


def add(ctx, rows, yes=False):
    """Copy the builds and runs of plan_add to the archive, each checked (familiar.archive.transfer), a run whole
    with its builds; current keeps its own. Copies that are not the files kept are a warning first, and the user
    decides. One that cannot be copied is said at the end, after the others are copied; then FamiliarError."""
    problem_now = problem(ctx)
    if problem_now:
        raise FamiliarError(f"{problem_now}; nothing was copied")
    warnings = add_warnings(rows, free(ctx))
    for warning in warnings:
        ctx.log.warning("archive: %s", warning)
    total = act_output.mib(sum(r["size"] for r in rows))
    if warnings and not ctx.ui.confirm(f"Copy {count_text(rows)} to the archive ({total}) all the same?",
                                       warnings, yes):
        ctx.log.info("not done: archive add (the user said no)")
        raise FamiliarError("nothing was done")
    proj, (top, _) = act_config.need_project(ctx), folder(ctx)
    name = proj.card.name or proj.folder.name
    failed = []
    for row in rows:
        try:
            there = (store.pipelines_dir(top, name, row["pipeline"], store.ARCHIVE) if row["kind"] == "run"
                     else store.builds_dir(top, name, row["role"], row["variant"], store.ARCHIVE))
            copy = transfer.copy(row["path"], there, top)
        except store.ArchiveError as e:
            failed.append(f"{row['id']} ({e})")
            ctx.log.warning("archive: %s not added", row["id"])
            continue
        ctx.log.info("archive: %s added", row["id"])
        ctx.log.debug("archive: %s", copy)
    if failed:
        raise FamiliarError(f"not copied to the archive: {'; '.join(failed)}; "
                            f"copied: {len(rows) - len(failed)} of {len(rows)}")
    return rows


def part_text(archived):
    """The part a removal is from, in words: "current", or "the archive" (--archived)."""
    return "the archive" if archived else "current"


def plan_remove(ctx, idents, archived=False):
    """The builds and runs of pipelines to remove from current, or from the archive (archived): rows of _row and
    _run_row, with last_copy: true when the other part has no copy of it. A run goes with its builds; a build of a
    run may go alone (a warning). An ID that is not there is an error, and then nothing is removed."""
    proj = act_config.need_project(ctx)
    if not idents:
        raise UsageError("give the ID of a build or a run; see: familiar archive list (--runs)")
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    part, other = (store.ARCHIVE, store.CURRENT) if archived else (store.CURRENT, store.ARCHIVE)
    rows = []
    for ident in dict.fromkeys(idents):  # each once, in the order given
        found = _lookup(where, name, ident, part)
        if not found:
            raise _missing(ident, part)
        rows.append(dict(found[0], last_copy=not _lookup(where, name, ident, other)))
    return rows


def remove_warnings(rows, archived=False):
    """What the user must know before the builds and runs are removed: those that go for good, and the builds of a
    run that go without it."""
    of_runs = [f"WARNING: {r['id']} is a build of the run {r['run']}: the run keeps its result and logs, the build "
               "is shown as removed" for r in rows if r["run"]]
    if archived:
        return of_runs + [f"WARNING: {r['id']} is the last copy (it is not in current): it goes for good"
                          for r in rows if r["last_copy"]]
    return of_runs + [f"WARNING: {r['id']} is not in the archive: it goes for good; keep it first with familiar "
                      f"archive add {r['run'] or r['id']}" for r in rows if r["last_copy"]]


def remove_question(rows, archived=False):
    """The question before the builds and runs of plan_remove are removed."""
    total = act_output.mib(sum(r["size"] for r in rows))
    return f"Remove these {count_text(rows)} from {part_text(archived)} ({total})? This cannot be undone."


def remove(ctx, rows, archived=False, yes=False):
    """Remove the builds of plan_remove from their part, after a yes (the list, its size and the warnings of the
    ones that go for good); a copy in the other part stays. A build that cannot be removed is said at the end, after
    the others; then FamiliarError."""
    where = part_text(archived)
    warnings = remove_warnings(rows, archived)
    if not ctx.ui.confirm(remove_question(rows, archived), build_lines(rows) + warnings, yes):
        ctx.log.info("not done: archive remove (the user said no)")
        raise FamiliarError("nothing was removed")
    failed = []
    for row in rows:
        try:
            store.remove(row["path"])
        except store.ArchiveError as e:
            failed.append(f"{row['id']} ({e})")
            ctx.log.warning("archive: %s not removed from %s", row["id"], where)
            continue
        ctx.log.info("archive: %s removed from %s%s", row["id"], where, ", the last copy" if row["last_copy"] else "")
    if failed:
        raise FamiliarError(f"not removed from {where}: {'; '.join(failed)}; "
                            f"removed: {len(rows) - len(failed)} of {len(rows)}")
    return rows


def copy_and_remove(ctx, rows):
    """Remove the builds and runs of plan_remove from current, the user has said yes: those that are not in the
    archive are copied there first (a build of a run: its whole run), each checked. When a copy fails, or is still
    not there, nothing is removed (FamiliarError). The rows removed, as plan_remove gives them again."""
    kept = list(dict.fromkeys(r["run"] or r["id"] for r in rows if r["last_copy"]))
    try:
        copies = plan_add(ctx, kept) if kept else []
        if copies:
            add(ctx, copies)
    except FamiliarError as e:
        raise FamiliarError(f"{e}; nothing was removed") from e
    again = plan_remove(ctx, [r["id"] for r in rows])
    missing = [r["id"] for r in again if r["last_copy"]]
    if missing:
        raise FamiliarError(f"not in the archive after the copy: {', '.join(missing)}; nothing was removed")
    return remove(ctx, again, yes=True)


def flash_commands(ctx, path):
    """The names of the commands that can flash the build in this folder (choose): they have needs and use {file},
    the build is of a variant of theirs and holds the copy of the file they need; in the order of the project. A
    build.json that cannot be read is an error."""
    proj = act_config.need_project(ctx)
    record = store.record(path)
    if record is None:
        raise UsageError(f"build {path.name}: its build.json cannot be read")
    return [command.name for command in proj.commands.values()
            if flashes(command) and _fits(proj, command, record)
            and _copy_of(record, _needed_name(proj, command, record))]


def plan_tag(ctx, ident, tag):
    """The copies of a build to tag, current first: rows (id, part, role, variant, was: the tag it has, None: none;
    path), and the warnings of the tag (familiar.archive.tags; "": the tag taken away). An ID in neither part, or a
    build.json that cannot be read, is an error, and then nothing is tagged; a build that has the tag already gives
    no rows."""
    proj = act_config.need_project(ctx)
    tag = tag or None
    warnings = tags.check(tag) if tag else []
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    if any(store.find_run(where, name, ident, part) for part in store.PARTS):
        raise UsageError(f"{ident} is a run of a pipeline: archive tag is for a build; a run gets its tag when it "
                         "runs: familiar pipeline run NAME --tag TAG")
    rows = []
    for part in store.PARTS:
        for role, variant, path in store.find(where, name, ident, part):
            found = store.record(path)
            if found is None:
                raise FamiliarError(f"{ident}: the build.json in {part_text(part == store.ARCHIVE)} cannot be read; "
                                    "nothing was tagged")
            was = found.get("tag") if isinstance(found.get("tag"), str) else None
            rows.append({"id": ident, "part": part, "role": role, "variant": variant, "was": was, "path": path})
    if not rows:
        raise UsageError(f"no build {ident} in current or in the archive; see: familiar archive list (--archived)")
    if all(r["was"] == tag for r in rows):
        ctx.ui.notice(f"{ident}: {f'tagged {tag}' if tag else 'has no tag'} already, nothing to change")
        return [], warnings
    return rows, warnings


def _tag_name(tag):
    return tag if tag else "none"


def tag_text(rows, tag, done):
    """What the tagging does or did, as one line: the ID, the tag, the one it had and where."""
    ident = rows[0]["id"]
    where = " and ".join(part_text(r["part"] == store.ARCHIVE) for r in rows)
    was = ", ".join(dict.fromkeys(_tag_name(r["was"]) for r in rows))
    if tag:
        return f"{'tagged' if done else 'would tag'} {ident} {tag} (was {was}) in {where}"
    return f"{'took the tag away from' if done else 'would take the tag away from'} {ident} (was {was}) in {where}"


def kept_by_rule(ctx, rows, tag):
    """(the pattern of [archive] keep, the row of current) when tagging the build makes it go to the archive by
    itself: the tag matches, it ended ok and it is not in the archive yet; else None."""
    pattern = keep_pattern(ctx.project, tag or None)
    if not pattern or any(r["part"] == store.ARCHIVE for r in rows):
        return None
    current = next((r for r in rows if r["part"] == store.CURRENT), None)
    if current is None or (store.record(current["path"]) or {}).get("result") != "ok":
        return None
    if store.run_of(current["path"]):  # a build of a run goes to the archive only with its run
        return None
    return pattern, current


def tag(ctx, rows, tag):
    """Write the tag ("": none) in the build.json of each copy of plan_tag; a tag of [archive] keep makes the build
    go to the archive by itself (kept_by_rule). A copy that cannot be written is said at the end, after the others;
    then FamiliarError."""
    rule = kept_by_rule(ctx, rows, tag)
    tag = tag or None
    failed, done = [], []
    for row in rows:
        found = store.record(row["path"])
        try:
            if found is None:
                raise OSError(0, "its build.json cannot be read")
            store.write_record(row["path"], dict(found, tag=tag))
        except OSError as e:
            failed.append(f"{part_text(row['part'] == store.ARCHIVE)} ({e.strerror})")
            continue
        done.append(row)
    if done:
        was = ", ".join(dict.fromkeys(_tag_name(r["was"]) for r in done))
        where = " and ".join(part_text(r["part"] == store.ARCHIVE) for r in done)
        what = f"tagged {tag}" if tag else "untagged"
        ctx.log.info("archive: %s %s (was %s) in %s", rows[0]["id"], what, was, where)
    if failed:
        ctx.log.warning("archive: %s not tagged in %d of %d", rows[0]["id"], len(failed), len(rows))
        tagged = " and ".join(part_text(r["part"] == store.ARCHIVE) for r in done) or "none"
        raise FamiliarError(f"{rows[0]['id']}: the tag could not be written in {'; '.join(failed)}; "
                            f"tagged in: {tagged}")
    if rule:
        pattern, current = rule
        _keep_for_good(ctx, current["role"], current["variant"], current["path"], tag, pattern)
    return rows


def info(ctx):
    """What is kept in the archive and where: the folder and where it comes from, the folders of the project, of its
    current and of its archive with their size (bytes), the limit of current, the commands that keep their build
    with their two lists of files (as written in the file), the builds in current and in the archive by role and
    variant; free: the free bytes on the disk of the folder (None: they cannot be read)."""
    proj = act_config.need_project(ctx)
    where, source = folder(ctx)
    name = proj.card.name or proj.folder.name
    problem_now = store.folder_problem(where)
    if source == "default" and problem_now == "does not exist":
        problem_now = None  # made with the first build
    project_folder, current = store.project_dir(where, name), store.current_dir(where, name)
    kept_for_good = store.archive_dir(where, name)
    text = _text(proj.path)
    folder_source = None
    if source == "user config":
        folder_source = _source(ctx.user_path, reading.find_line(_text(ctx.user_path), "archive", "folder"))

    def of(command):
        return _source(proj.path, reading.entry_line(text, "commands", command.name))

    return {
        "folder": str(where), "from": source, "source": folder_source, "problem": problem_now,
        "size": paths.size(where), "free": paths.free(where),
        "project": name, "project_folder": str(project_folder), "project_size": paths.size(project_folder),
        "current": {"folder": str(current), "limit": store.LIMIT, "size": paths.size(current),
                    "builds": store.count(where, name)},
        "archive": {"folder": str(kept_for_good), "size": paths.size(kept_for_good),
                    "builds": store.count(where, name, store.ARCHIVE)},
        "commands": [{"name": c.name, "flash": list(c.archive_flash), "info": list(c.archive_info), "source": of(c)}
                     for c in proj.commands.values() if keeps(c)],
        "flash_commands": [{"name": c.name, "needs": c.needs, "source": of(c)}
                           for c in proj.commands.values() if flashes(c)],
        "runs": {"limit": store.RUN_LIMIT, "current": store.count_runs(where, name),
                 "archive": store.count_runs(where, name, store.ARCHIVE)},
        "keep": {"patterns": list(proj.keep),
                 "source": _source(proj.path, reading.find_line(text, "archive", "keep")) if proj.keep else None},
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
    free_text = f"; free on its disk: {act_output.gib(data['free'])}" if data["free"] is not None else ""
    lines = [f"archive folder: {data['folder']} (from {shown_from}), {mib(data['size'])}{free_text}"]
    if data["problem"]:
        lines.append(f"  it {data['problem']}: no build is kept until it is right (familiar config path archive)")
    lines.append(f"this project:   {data['project_folder']}, {mib(data['project_size'])}")
    lines.append(f"current:        {current['folder']}, {mib(current['size'])}")
    lines.append(f"  the last {current['limit']} builds of each role and variant; the oldest go")
    archived = data["archive"]
    lines.append(f"archive:        {archived['folder']}, {mib(archived['size'])}")
    lines.append("  the builds you keep for good: copies of builds of current (familiar archive add); no limit")
    keep = data["keep"]
    if keep["patterns"]:
        lines.append(f"  by themselves: the builds ok tagged {', '.join(keep['patterns'])} "
                     f"([archive] keep, {_source_text(keep['source'])})")
    else:
        lines.append('  none by themselves: [archive] keep = ["v*.*.*"] in the project configuration does it')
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
    lines.append(f"builds in the archive: {sum(r['builds'] for r in archived['builds'])}")
    lines += [f"  {r['role']}/{r['variant']}  {r['builds']}  {mib(r['size'])}" for r in archived["builds"]]
    runs = data["runs"]
    lines.append(f"runs of pipelines in current: {sum(r['runs'] for r in runs['current'])} (the last "
                 f"{runs['limit']} of each pipeline, with their builds; the oldest go)")
    lines += [f"  {r['pipeline']}  {r['runs']}  {mib(r['size'])}" for r in runs["current"]]
    lines.append(f"runs of pipelines in the archive: {sum(r['runs'] for r in runs['archive'])}")
    lines += [f"  {r['pipeline']}  {r['runs']}  {mib(r['size'])}" for r in runs["archive"]]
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


def _ids(where, name, part):
    """The builds of a part, those of its runs too: {(role, variant, ID)}."""
    return {(role, variant, build) for role, variant, place in store.groups(where, name, part, runs=True)
            for build in store.builds(place)}


def list_all(ctx, archived=False, tag=None):
    """The builds of the project in current, or in the archive (archived), those of the runs of its pipelines too: a
    row for each (role, variant, id, time, command, result, tag, size in bytes, path, run: the ID of its run or
    None, in_current, in_archive: where a copy of it is), by role and variant, the newest first in each; tag: only
    the builds of that tag."""
    tag = _tag_filter(tag)
    proj = act_config.need_project(ctx)
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    part, other = (store.ARCHIVE, store.CURRENT) if archived else (store.CURRENT, store.ARCHIVE)
    elsewhere = _ids(where, name, other)
    by_group = {}
    for role, variant, place in store.groups(where, name, part, runs=True):
        by_group.setdefault((role, variant), []).extend(place / build for build in store.builds(place))
    rows = []
    for role, variant in sorted(by_group):
        for path in sorted(by_group[role, variant], key=lambda p: store.order(p.name), reverse=True):
            there = (role, variant, path.name) in elsewhere
            row = _build_row(role, variant, path)
            run = store.run_of(path)
            if tag is None or row["tag"] == tag:
                rows.append(dict(row, run=run.name if run else None, in_current=not archived or there,
                                 in_archive=archived or there))
    return rows


def list_lines(rows, archived=False, tag=None):
    """The result of list_all as lines to read (the command line): a heading for each role and variant; then whether
    the other part has a copy too, and the run a build is of."""
    if not rows and tag:
        return [f"no builds tagged {tag} in {part_text(archived)}"]
    if not rows:
        if archived:
            return ["no builds in the archive (familiar archive add ID copies one of current there)"]
        return ["no builds in current (a command keeps its build with archive_flash or archive_info)"]
    by_group = {}
    for row in rows:
        by_group.setdefault((row["role"], row["variant"]), []).append(row)
    widths = {key: max(len(r[key] or "") for r in rows) for key in ("id", "command", "result", "tag")}
    lines = []
    for (role, variant), found in by_group.items():
        lines.append(f"{role}/{variant} ({len(found)}, {act_output.mib(sum(r['size'] for r in found))}):")
        for r in found:
            copy = ("in current" if r["in_current"] else "-") if archived else (
                "archived" if r["in_archive"] else "-")
            run = f"  run {r['run']}" if r["run"] else ""
            if r["time"] is None:
                lines.append(f"  {r['id']:<{widths['id']}}  build.json unreadable  {act_output.mib(r['size'])}  "
                             f"{copy}{run}")
            else:
                cells = [f"{r[key] or '-':<{widths[key]}}" for key in ("id", "command", "result", "tag")]
                lines.append(f"  {'  '.join(cells)}  {act_output.mib(r['size'])}  {copy}{run}")
    return lines


def _run_list_row(pipeline, path):
    """One run of a pipeline as a row: pipeline, id, time, result, steps, builds (there now), removed (the builds of
    its steps that are not there any more), tag, size, path; time, result, steps and tag None when its run.json
    cannot be read."""
    found = store.run_record(path) or {}
    when, result, steps, tag = (found.get(key) for key in ("time", "result", "steps", "tag"))
    try:
        when = datetime.fromisoformat(when).strftime("%Y-%m-%d %H:%M:%S") if isinstance(when, str) else None
    except ValueError:
        when = None
    there = {build.name for build in store.run_builds(path)}
    if not (when and isinstance(result, str) and isinstance(steps, list)):
        return {"pipeline": pipeline, "id": path.name, "time": None, "result": None, "steps": None,
                "builds": len(there), "removed": 0, "tag": None, "size": paths.size(path), "path": path}
    built = {s["build"] for s in steps if isinstance(s, dict) and isinstance(s.get("build"), str)}
    return {"pipeline": pipeline, "id": path.name, "time": when, "result": result, "steps": len(steps),
            "builds": len(there), "removed": len(built - there), "tag": tag if isinstance(tag, str) else None,
            "size": paths.size(path), "path": path}


def list_runs(ctx, archived=False, tag=None):
    """The runs of the pipelines of the project in current, or in the archive (archived): a row for each
    (_run_list_row, with in_current, in_archive), by pipeline, the newest first; tag: only the runs of that tag."""
    tag = _tag_filter(tag)
    proj = act_config.need_project(ctx)
    where, _ = folder(ctx)
    name = proj.card.name or proj.folder.name
    part, other = (store.ARCHIVE, store.CURRENT) if archived else (store.CURRENT, store.ARCHIVE)
    elsewhere = {(pipeline, run) for pipeline, place in store.run_groups(where, name, other)
                 for run in store.builds(place)}
    rows = []
    for pipeline, place in store.run_groups(where, name, part):
        for run in reversed(store.builds(place)):
            there = (pipeline, run) in elsewhere
            row = _run_list_row(pipeline, place / run)
            if tag is None or row["tag"] == tag:
                rows.append(dict(row, in_current=not archived or there, in_archive=archived or there))
    return rows


def list_runs_lines(rows, archived=False, tag=None):
    """The result of list_runs as lines to read: a heading for each pipeline; then whether the other part has a
    copy too."""
    if not rows and tag:
        return [f"no runs tagged {tag} in {part_text(archived)}"]
    if not rows:
        if archived:
            return ["no runs in the archive (familiar archive add run.ID copies one of current there)"]
        return ["no runs in current (familiar pipeline run keeps every run)"]
    by_pipeline = {}
    for row in rows:
        by_pipeline.setdefault(row["pipeline"], []).append(row)

    def what(r):
        removed = f", {r['removed']} removed" if r["removed"] else ""
        return f"{r['steps']} step(s)  {r['builds']} build(s){removed}"

    widths = {key: max(len(r[key] or "") for r in rows) for key in ("id", "result", "tag")}
    widths["what"] = max(len(what(r)) for r in rows if r["time"] is not None) if any(r["time"] for r in rows) else 0
    lines = []
    for pipeline, found in by_pipeline.items():
        lines.append(f"{pipeline} ({len(found)}, {act_output.mib(sum(r['size'] for r in found))}):")
        for r in found:
            copy = ("in current" if r["in_current"] else "-") if archived else (
                "archived" if r["in_archive"] else "-")
            if r["time"] is None:
                lines.append(f"  {r['id']:<{widths['id']}}  run.json unreadable  {act_output.mib(r['size'])}  {copy}")
            else:
                cells = [f"{r['id']:<{widths['id']}}", f"{r['result']:<{widths['result']}}",
                         f"{what(r):<{widths['what']}}", f"{r['tag'] or '-':<{widths['tag']}}"]
                lines.append(f"  {'  '.join(cells)}  {act_output.mib(r['size'])}  {copy}")
    return lines


# --- what a build or a run holds, to read (the TUI) ------------------------------------------------------------------

LOG_LINES = 500  # the last lines of a log shown at once
_COLOURS = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")  # what a program writes to colour its output
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def details(path):
    """What the build.json of a build, or the run.json of a run of a pipeline (its ID starts with run.), says; None
    when it cannot be read."""
    return store.run_record(path) if path.name.startswith(store.RUN_PREFIX) else store.record(path)


def step_log(run, step):
    """The log of a step of a run (a step of its run.json): its log in logs/, or the build.log of the build it kept;
    None: it has none, or its build was removed."""
    if not isinstance(step, dict):
        return None
    name = step.get("log")
    if isinstance(name, str):
        path = run / "logs" / name
        return path if Path(name).name == name and not name.startswith(".") and path.is_file() else None
    built = step.get("build")
    if isinstance(built, str):
        found = next((b for b in store.run_builds(run) if b.name == built), None)
        if found is not None and (found / "build.log").is_file():
            return found / "build.log"
    return None


def log_tail(path, count=LOG_LINES):
    """The last count lines of a log, to read on the screen: ([lines], whether it has more). Read from its end, so a
    log of days is as quick as a short one; the colours a program writes are taken away, other control characters
    shown as ?. FamiliarError when it cannot be read."""
    try:
        with path.open("rb") as f:
            position = f.seek(0, os.SEEK_END)
            data = b""
            while position > 0 and data.count(b"\n") <= count:
                step = min(1 << 16, position)
                position -= step
                f.seek(position)
                data = f.read(step) + data
    except OSError as e:
        raise FamiliarError(f"{path.name} cannot be read: {e.strerror}") from None
    lines = data.decode("utf-8", errors="replace").splitlines()
    more = position > 0 or len(lines) > count
    return [_CONTROL.sub("?", _COLOURS.sub("", line)) for line in lines[-count:]], more
