# SPDX-License-Identifier: Apache-2.0
"""familiar pipeline history: how the pipelines ended (familiar.history.pipelines), written down by their runs."""

from pathlib import Path

from ..common.errors import FamiliarError, UsageError
from ..history import pipelines as pipeline_history
from ..project import pipeline
from .act_config import need_project
from .act_history import LAST, project_name, time_text


def add(ctx, result, began, run_id, parent=None, kept=None):
    """Write the result of a pipeline down (actions.act_pipeline.execution.run); parent: the id of the run it was a
    step of; kept: the ID of the run in the archive. As the history of the boards, it never stops the work: when it
    cannot be written, a warning."""
    steps = [dict(row, result=row["status"], saved=Path(row["saved"]).name if row["saved"] else None)
             for row in result["steps"]]
    run = {"run": run_id, "parent": parent, "time": began, "profile": ctx.profile, "project": project_name(ctx),
           "pipeline": result["pipeline"], "result": result["status"], "seconds": result["seconds"], "kept": kept}
    try:
        pipeline_history.add(run, steps, ctx.history_folder)
    except OSError as e:
        ctx.ui.notice(f"warning: the history of the pipelines cannot be written ({e.strerror}): this run is not in it")
        ctx.log.warning("pipeline history not written: %s", e.strerror)


def show(ctx, name=None, last=LAST, every_project=False):
    """The runs, the newest first (familiar.history.pipelines.runs): of the project of this run, or of every project;
    name: only of this pipeline; last: this many at most (None: all)."""
    proj = None if every_project else need_project(ctx)
    if last is not None and last < 1:
        raise UsageError("--last must be a positive number, e.g. 50")
    file = pipeline_history.path(ctx.history_folder)
    try:
        events, wrong = pipeline_history.read(ctx.history_folder)
    except OSError as e:
        raise FamiliarError(f"the history of the pipelines cannot be read ({e.strerror}): {file}") from None
    if wrong:
        ctx.ui.notice(f"warning: {wrong} line(s) of {file} are not understood and not shown")
    found = pipeline_history.runs(events)
    if proj is not None:
        found = [run for run in found if run["project"] == project_name(ctx)]
    if name is not None:
        found = [run for run in found if run["pipeline"] == name]
        if not found and not (proj and proj.pipelines and name in proj.pipelines.by_name):
            raise UsageError(f"no pipeline '{name}' in the history" + (
                ", nor in the project; see: familiar pipeline list" if proj else ""))
    return found[:last]


def latest(ctx):
    """{pipeline of this project: its last run}. For the list of pipelines: a history that cannot be read is an empty
    one there."""
    try:
        events, _ = pipeline_history.read(ctx.history_folder)
    except OSError:
        events = []
    found = {}
    for run in pipeline_history.runs(events):
        if run["project"] == project_name(ctx):
            found.setdefault(run["pipeline"], run)
    return found


def seconds_text(seconds):
    """"41s", "2m 05s", "1h 02m"."""
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02}s"
    return f"{seconds // 3600}h {seconds % 3600 // 60:02}m"


def ended_at(run):
    """"at step 3, flash blinky on xiao-1": the step that ended a run; "" for one that ended well."""
    step = next((s for s in run["steps"] if s["result"] not in ("ok", "not run")), None)
    if step is None:
        return ""
    what = pipeline.label(step["kind"], step["name"], step["variant"])
    return f"at step {step['number']}, {what}" + (f" on {step['board']}" if step["board"] else "")


def lines(found, with_project):
    """The result of show as lines to read; with_project: say which project and profile each was in; the last
    column: the ID of the run in the archive."""
    table = [(time_text(run["time"]), run["pipeline"], run["result"], seconds_text(run["seconds"]), ended_at(run),
              f"{run['project']}, profile {run['profile']}" if with_project else "", run["kept"] or "")
             for run in found]
    widths = [max((len(row[column]) for row in table), default=0) for column in range(7)]
    return ["  ".join(f"{cell:>{width}}" if column == 3 else f"{cell:<{width}}"
                      for column, (cell, width) in enumerate(zip(row, widths)) if width).rstrip() for row in table]
