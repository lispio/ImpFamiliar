# SPDX-License-Identifier: Apache-2.0
"""The runs of the pipelines kept in the archive (familiar.archive): the folder of a run, written while it runs,
with the builds of its steps (actions.act_archive) and the log of each step that keeps no build; run.json at its
end, whatever the result. In current/pipelines/<pipeline>/<run ID>/; the ID: run.NAME-TIME. Of one pipeline,
current keeps the last store.RUN_LIMIT runs: the oldest go with their builds; their copies in the archive stay. With
--auto-archive a run is copied to the archive at its end, whatever the result."""

import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..archive import snapshot, store, transfer
from ..common import paths, runner
from ..common.errors import FamiliarError
from . import act_archive

SCHEMA = 1  # of run.json
RECORD = "run.json"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass
class KeptRun:
    """One run being kept: its folder, not whole yet, and the names of the logs given to its steps."""

    temp: Path
    name: str  # its ID
    started: datetime
    began: float  # time.monotonic() at the start
    logs: set = field(default_factory=set)
    lock: object = field(default_factory=threading.Lock)  # steps at once take their logs at once


def start(ctx, pipeline_name):
    """A new run of a pipeline in current, its folder not whole yet (KeptRun)."""
    proj = ctx.project
    top, _ = act_archive.folder(ctx)
    where = store.pipelines_dir(top, proj.card.name or proj.folder.name, pipeline_name)
    try:
        temp, name = snapshot.start(top, where, f"{store.RUN_PREFIX}{pipeline_name}")
    except OSError as e:
        raise FamiliarError(f"the archive folder {top}: the run cannot be written there ({e.strerror}); "
                            "nothing was done") from None
    ctx.log.info("archive: %s started", name)
    return KeptRun(temp, name, datetime.now().astimezone(), time.monotonic())


def log_name(place, label, board=None):
    """The name of the log of a step: 02-flash-small-desk.log, 02.01-... for a step of a pipeline run by step 2."""
    number = ".".join(f"{int(n):02}" for n in place.split("."))
    words = _UNSAFE.sub("-", " ".join(p for p in (label, board) if p)).strip("-")
    return f"{number}-{words}.log" if words else f"{number}.log"


def open_log(kept, place, label, board=None):
    """(the log of a step in logs/ of the run, open, its lines with their time as with --save; its name)."""
    with kept.lock:
        folder = paths.private_dir(kept.temp / "logs")
        name = first = log_name(place, label, board)
        number = 1
        while name in kept.logs:  # a step twice on the same board, e.g. in parallel
            number += 1
            name = f"{first[:-len('.log')]}-{number}.log"
        kept.logs.add(name)
    return runner.open_save_file(folder / name), name


def finish(ctx, pipeline_name, kept, result, steps, tag=None, auto_archive=False):
    """Make the run whole at its end (result: of the run of the pipeline, None: it ended with an error of familiar):
    run.json with its tag and steps (place, kind, name, variant, board, result, seconds, log, build), then its
    name; auto_archive: then a copy of it in the archive (_copy). A run that cannot be written is said, not an
    error: the pipeline itself has ended as it did. Its folder, or None."""
    proj = ctx.project
    try:
        record = {
            "schema": SCHEMA,
            "id": kept.name,
            "pipeline": pipeline_name,
            "time": kept.started.isoformat(timespec="seconds"),
            "ended": datetime.now().astimezone().isoformat(timespec="seconds"),
            "duration_s": round(time.monotonic() - kept.began, 1),
            "result": result["status"] if result else "error",
            "profile": ctx.profile,
            "project": proj.card.name or proj.folder.name,
            "project_file_sha256": snapshot.sha256(proj.path),
            "pipelines_file_sha256": snapshot.sha256(proj.pipelines.path),
            "familiar": __version__,
            "tag": tag,
            "steps": steps,
        }
        final = snapshot.seal(kept.temp, kept.name, RECORD, record)
    except OSError as e:
        ctx.ui.notice(f"pipeline {pipeline_name}: the run could not be kept in the archive: {e.strerror}")
        ctx.log.warning("archive: %s not kept (%s)", kept.name, e.strerror)
        return None
    tagged = f" (tag {tag})" if tag else ""
    ctx.ui.notice(f"pipeline {pipeline_name}: kept in the archive{tagged}: {final}")
    ctx.log.info("archive: %s kept, %s%s", kept.name, record["result"], tagged)
    ctx.log.debug("archive: %s", final)
    if auto_archive:
        _copy(ctx, pipeline_name, final)
    _trim(ctx, pipeline_name, final.parent)
    return final


def _copy(ctx, pipeline_name, run):
    """--auto-archive: the run copied to the archive whole, with its builds and logs, checked as by archive add;
    current keeps its own. One that cannot be copied is said, not an error: the pipeline has ended as it did."""
    proj = ctx.project
    top, _ = act_archive.folder(ctx)
    there = store.pipelines_dir(top, proj.card.name or proj.folder.name, pipeline_name, store.ARCHIVE)
    try:
        copy = transfer.copy(run, there, top)
    except (store.ArchiveError, OSError) as e:
        reason = e.strerror if isinstance(e, OSError) and e.strerror else e
        ctx.ui.notice(f"WARNING: pipeline {pipeline_name}: {run.name} was not copied to the archive ({reason}); it "
                      f"is in current: familiar archive add {run.name}")
        ctx.log.warning("archive: %s not added (--auto-archive)", run.name)
        return
    ctx.ui.notice(f"pipeline {pipeline_name}: copied to the archive (--auto-archive): {copy}")
    ctx.log.info("archive: %s added (--auto-archive)", run.name)
    ctx.log.debug("archive: %s", copy)


def _trim(ctx, pipeline_name, where):
    """The oldest runs of the pipeline in current over the limit taken away, with their builds; the user is told
    which, and which of them are in the archive. One that cannot be taken away is said, not an error."""
    try:
        gone = store.trim(where, store.RUN_LIMIT)
    except store.ArchiveError as e:
        ctx.ui.notice(f"the oldest runs of pipeline {pipeline_name} could not be taken away from current: {e}")
        ctx.log.warning("archive: the oldest runs of %s not taken away", pipeline_name)
        return
    if not gone:
        return
    proj = ctx.project
    top, _ = act_archive.folder(ctx)
    kept_for_good = store.pipelines_dir(top, proj.card.name or proj.folder.name, pipeline_name, store.ARCHIVE)
    shown = [f"{g} (it is in the archive)" if (kept_for_good / g).is_dir() else g for g in gone]
    ctx.ui.notice(f"the oldest runs of pipeline {pipeline_name} taken away from current, with their builds (more "
                  f"than {store.RUN_LIMIT}): {', '.join(shown)}")
    ctx.log.info("archive: %d oldest run%s of %s taken away", len(gone), "" if len(gone) == 1 else "s",
                 pipeline_name)
