# SPDX-License-Identifier: Apache-2.0
"""The history of the pipelines: when each ran and how it ended, with its steps. One file for every project and
profile, next to the history of the boards: pipeline-history.jsonl (familiar.history.journal).

A run is a line with event "pipeline" and a line with event "step" for each step (for each of its boards), written
together when the run ends:

    schema       1, the version of this format
    id           of the line, unique
    run          of the run, the same in all its lines
    time         when the run began, UTC, ISO 8601
    event        pipeline or step
    profile      the profile it was done in
    project      the name of the project
    pipeline     the name of the pipeline
    parent       the run of the pipeline that ran it as a step, null: the user ran it
    result       pipeline: ok, failed, stopped (a step took longer than its duration), interrupted; step: these,
                 disconnected, or not run
    seconds      how long it took, null: not run
    number       step: which one, from 1
    kind         step: run, script, monitor or pipeline (the steps of that one are in a run of its own, see parent)
    name         step: the command, the script or the pipeline
    variant      step: the variant of the command
    board        step: the board it was done on
    saved        step: the name of the file its output was saved to, without the folder
    kept         pipeline: the ID of the run in the archive (run.NAME-TIME), null: not kept, or a run of a pipeline
                 run by another one (it is in the run of that one)

Never here: arguments, folders, identifiers, the output of the programs. A run that did not start is not here.
"""

from .journal import Journal, now  # noqa: F401  (now: for the time a run began)

FIELDS = ("schema", "id", "run", "time", "event", "profile", "project", "pipeline", "result", "seconds", "number",
          "kind", "name", "variant", "board", "saved", "parent", "kept")
RUN_FIELDS = ("run", "parent", "time", "profile", "project", "pipeline", "result", "seconds", "kept")
STEP_FIELDS = ("number", "kind", "name", "variant", "board", "result", "seconds", "saved")
_journal = Journal("pipeline-history.jsonl", 1, FIELDS, ("run", "time", "event", "pipeline", "result"))

path, read = _journal.path, _journal.read


def add(run, steps, folder=None):
    """Add a run (RUN_FIELDS) and its steps (STEP_FIELDS); OSError when the file cannot be written."""
    common = {key: run[key] for key in ("run", "parent", "time", "profile", "project", "pipeline")}
    _journal.add([dict(common, event="pipeline", result=run["result"], seconds=run["seconds"], kept=run.get("kept"))]
                 + [dict(common, event="step", **{key: step[key] for key in STEP_FIELDS}) for step in steps], folder)


def runs(events):
    """The runs, the newest first: RUN_FIELDS, and steps (STEP_FIELDS each)."""
    found = {}
    for event in events:
        if event["event"] == "pipeline":
            found[event["run"]] = {key: event[key] for key in RUN_FIELDS} | {"steps": []}
        elif event["event"] == "step" and event["run"] in found:
            found[event["run"]]["steps"].append({key: event[key] for key in STEP_FIELDS})
    return list(found.values())[::-1]
