# SPDX-License-Identifier: Apache-2.0
"""The pipelines in the TUI: the rows of their panel and of their steps, the details and the history as Sections."""

from .. import actions
from ..project import fill
from .info import Row, Section

RUNS_SHOWN = 100  # runs in a tab of a history; the command line shows as many as it is asked for
_COLOURS = {"ok": "ok", "failed": "problem"}


def pipeline_rows(rows):
    """The rows of the panel Pipelines (actions.act_pipeline.listing.list_all): (name, last run, help), a key for
    each."""
    found = []
    for row in rows:
        last = row["last_run"]
        ended = f"{last['result']}, {actions.act_history.short_time_text(last['time'])}" if last else ""
        found.append((row["name"], (row["name"], ended, row["help"])))
    return found


def step_rows(row):
    """The rows of the panel under it: the steps of a pipeline, one after another."""
    return [(str(number), (str(number), step)) for number, step in enumerate(row["steps"], 1)]


def run_rows(runs, with_name):
    """Runs (actions.act_pipeline_history.show) as rows: the time, how it ended, the step that ended it."""
    rows = []
    for run in runs[:RUNS_SHOWN]:
        ended = f"{run['result']}, {actions.act_pipeline_history.seconds_text(run['seconds'])}"
        rows.append(Row(actions.act_history.time_text(run["time"]),
                        f"{run['pipeline']}: {ended}" if with_name else ended,
                        actions.act_pipeline_history.ended_at(run) or None, _COLOURS.get(run["result"])))
    return tuple(rows) or ("nothing yet",)


def pipeline_sections(data, runs):
    """The details of a pipeline (actions.act_pipeline.listing.details): its steps with what each runs, and its
    history."""
    steps = [Row("help", data["help"] or None), Row("file", data["file"])]
    for place, step in actions.act_pipeline.planning.numbered(data["steps"]):
        what = actions.act_pipeline.planning.heading(step)
        under = [fill.show(command) for command in step["steps"]] + (
            [f"problem: {step['problem']}"] if step["problem"] else [])
        steps.append(Row(f"{place}.", what, "\n".join(under) or None, "problem" if step["problem"] else None))
    return [Section("Steps", tuple(steps)), Section("History", run_rows(runs, with_name=False))]
