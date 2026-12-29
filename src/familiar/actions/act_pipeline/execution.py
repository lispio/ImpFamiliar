# SPDX-License-Identifier: Apache-2.0
"""Running a planned pipeline (familiar.actions.act_pipeline.planning): the question before its first step, its
steps one after another, what is parallel at once, and how it ended (summary). Every run is kept in the archive
(actions.act_pipeline_archive): the builds of its steps, the log of every other step, run.json."""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from pathlib import Path

from ...archive import tags
from ...boards import usb
from ...common import runner
from ...common.errors import ConfigError, FamiliarError
from ...history.journal import now
from ...project import pipeline
from .. import act_archive, act_board, act_config, act_monitor, act_pipeline_archive, act_pipeline_history
from .. import act_running, act_script
from .. import act_run as command_run
from ..act_pipeline_history import seconds_text
from .planning import PlannedStep, _arguments, _command, _commands, _data, _endless, lines, numbered

PORT_WAIT_S = 10  # how long a board may be away between two steps: after a flash it connects again
POLL_S = 0.2


def _warnings(ctx, proj, planned):
    """(lines about what happens to each board, the names of the boards whose port is used now by something that will
    be stopped); an error when a port is used by what familiar does not stop."""
    lines, in_use = [], set()
    for p in planned.leaves:
        for target in p.targets:
            if p.step.kind == "monitor":
                found = act_monitor.reset_warnings(act_board.reset_of(ctx, target) if p.step.reset else None)
            else:
                found = command_run.warnings_of(ctx, *_command(proj, p.step), target)
            _, _, port_warnings = act_board.port_state(ctx, target)
            if port_warnings:
                in_use.add(target.board.name)
            lines += [line for line in act_board.warning_lines(target, found + port_warnings) if line not in lines]
    return lines, in_use


def _port_now(ctx, target):
    """The port of the board now: after a flash it may connect again, on another one. A board that does not present
    itself: the same port. None when it does not come back in time, or the user stops the pipeline."""
    deadline = time.monotonic() + PORT_WAIT_S
    while not ctx.ui.stop.is_set():
        port = usb.find_again(target.port, target.board)
        if port is not None:
            return port
        if time.monotonic() >= deadline:
            return None
        time.sleep(POLL_S)
    return None


def _run_step(ctx, proj, name, step, target, saved, save, yes, kept=None, place="", row=None, tag=None):
    """Run a step (on one board, when it has boards); how it ended: "ok", "failed", "stopped" (it took longer than its
    duration), "interrupted" or "disconnected". name: of the pipeline; saved: the files for {saved}; save: its own
    file or None; kept: the run in the archive (KeptRun; None: not kept), place: of the step, e.g. "2.1"; row: of
    its result, which gets the name of its log or the ID of its build; tag: of the builds it keeps."""
    if target is not None:
        port = _port_now(ctx, target)
        if port is None:
            if ctx.ui.stop.is_set():
                return "interrupted"
            raise FamiliarError(f"board {target.board.name} is not connected any more")
        target = replace(target, port=port)
    duration = runner.parse_duration(step.duration) if step.duration else None
    command = _command(proj, step)
    log, built = None, []
    if kept is not None and not (command[0] and act_archive.keeps(command[0])):  # a build has its build.log
        log, name_of_log = act_pipeline_archive.open_log(kept, place, step.label(),
                                                         target.board.name if target else None)
        if row is not None:
            row["log"] = name_of_log
    try:
        if step.kind == "monitor":
            status = act_monitor.watch(ctx, reset=step.reset, save=save, duration=duration,
                                       duration_text=step.duration, yes=yes, chosen=target, pipeline=name, log=log)
        elif step.kind == "script":
            status = act_script.run(ctx, act_script.plan(ctx, step.name, _arguments(proj, step, saved)), save,
                                    duration, step.duration, log).status
        else:
            planned = command_run.Planned(*command, target, _commands(ctx, proj, step, target, saved), step.label(),
                                          tag=tag)
            status = command_run.run(ctx, planned, save, duration, step.duration, yes, pipeline=name,
                                     run_folder=kept.temp if kept else None, log=log, built=built).status
    finally:
        if log is not None:
            log.close()
        if built and row is not None:
            row["build"] = built[0]
    if _endless(proj, step) and status == ("stopped" if step.duration else "interrupted"):
        return "ok"  # its only way to end: the time, or the user at the last step
    return status


def _save_path(ctx, step, target, taken):
    """A new file for the output of a step, named as --save does it; taken: the files of those that start with it."""
    kind = None if step.kind == "run" else step.kind
    name = Path(step.name).stem if step.kind == "script" else step.name
    return str(act_running.save_path(ctx, (kind, name, step.variant, target.board.name if target else None), "", taken))


@dataclass
class _Run:
    """What the whole run shares, also the pipelines it runs: they may work at once."""

    proj: object
    yes: bool  # --yes: every question is answered
    in_use: set  # the boards whose port is used now by something that will be stopped: the user has agreed
    kept: object = None  # act_pipeline_archive.KeptRun: the run in the archive; None: it is not kept
    tag: str | None = None  # of the run and of every build it keeps
    files: list = field(default_factory=list)  # given to a step already, maybe not there yet
    lock: object = field(default_factory=threading.Lock)


@dataclass
class _Job:
    """A step on one of its boards (target None: not on a board): what is run at a time."""

    p: PlannedStep
    target: object
    row: dict  # of the result
    place: str  # of its step, e.g. "2", or "2.1" in a pipeline that is the step 2
    first: bool = True  # of its step: the one that waits for delay
    save: str | None = None
    saved: list = field(default_factory=list)  # the files there are after it

    @property
    def step(self):
        return self.p.step

    @property
    def board(self):
        return self.target.board.name if self.target else None

    @property
    def what(self):
        return self.step.label() + (f" on {self.board}" if self.board else "")


def _jobs(group, before):
    """The jobs of the planned steps of a group; before: of their places."""
    jobs = []
    for p in group:
        for n, target in enumerate(p.targets or (None,)):
            row = {"number": p.step.number, "kind": p.step.kind, "name": p.step.name, "variant": p.step.variant,
                   "board": target.board.name if target else None, "status": "not run", "seconds": None, "saved": None,
                   "inner": None, "log": None, "build": None}
            jobs.append(_Job(p, target, row, f"{before}{p.step.number}", first=n == 0 or p.step.parallel))
    return jobs


def _give_files(ctx, run, jobs):
    """A file for each job that saves; just before they start, as the time is in its name."""
    with run.lock:
        for job in jobs:
            if job.step.save:
                job.save = _save_path(ctx, job.step, job.target, run.files)
                run.files.append(job.save)


def _do(ctx, run, name, run_id, total, job, saved, yes):
    """Wait for the delay of a job and run it; its row says how it ended. name, run_id: of the pipeline it is in;
    yes: its question was asked before."""
    clock = time.monotonic()
    try:
        if job.step.delay and job.first:
            ctx.ui.notice(f"waiting {job.step.delay} before {job.what}")
            if ctx.ui.stop.wait(runner.parse_duration(job.step.delay)):
                job.row["status"] = "interrupted"
                return
            clock = time.monotonic()
        ctx.ui.notice(f"[{job.place}/{total}] {job.what}")
        if job.p.inner:
            result, job.saved = _run(ctx, run, job.p.inner, f"{job.place}.", run_id)
            ended, job.row["inner"] = result["status"], result["steps"]
        else:
            ended = _run_step(ctx, run.proj, name, job.step, job.target, saved, job.save, yes, run.kept, job.place,
                              job.row, run.tag)
    except KeyboardInterrupt:  # between the programs: they have their own
        ended = "interrupted"
    except FamiliarError as e:
        ctx.ui.notice(f"{job.what}: {e}")
        ctx.log.debug("pipeline %s: step %d: %s", name, job.step.number, e)
        ended = "failed"
    if job.save and Path(job.save).is_file():  # also of a step that failed: the reason may be in it
        job.row["saved"], job.saved = job.save, [job.save]
    job.row.update(status=ended, seconds=round(time.monotonic() - clock))
    ctx.log.info("pipeline %s: step %d of %d, %s: %s", name, job.step.number, total, job.what, ended)


def _do_at_once(ctx, jobs, do):
    """do(ctx, job) for all the jobs at once, each with a Ui of its own; Ctrl+C stops them all, as a stop of the view
    does. Returns when all of them have ended."""
    names = []
    for job in jobs:
        name = job.board or (job.step.name if job.p.inner else job.step.label())
        same = sum(job_name.split(" #")[0] == name for job_name in names)
        names.append(f"{name} #{same + 1}" if same else name)  # e.g. a command twice, with other arguments
    lock, width = threading.Lock(), max(map(len, names))

    def work(job, name):
        ui = ctx.ui.part(name, lock, width)
        try:
            do(replace(ctx, ui=ui), job)
        finally:
            ui.end(job.row["status"])

    with ThreadPoolExecutor(len(jobs)) as pool:
        working = [pool.submit(work, job, name) for job, name in zip(jobs, names)]
        while True:
            try:
                wait(working)
                break
            except KeyboardInterrupt:
                ctx.ui.stop.set()
    for done in working:
        done.result()  # an error that is a bug is not lost


def _status(jobs):
    """How jobs ended, as one: "ok", or the first of these that one of them did."""
    ended = [job.row["status"] for job in jobs]
    for status in ("interrupted", "failed", "disconnected", "stopped"):
        if status in ended:
            return "failed" if status == "disconnected" else status
    return "ok"


def _run(ctx, run, planned, before="", parent=None):
    """The steps of a pipeline that was asked about: (its result, the files {saved} stands for after it). before: of the
    places of its steps, parent: the id of the run it is a step of, when another pipeline runs it."""
    name, total, run_id = planned.pipeline.name, planned.pipeline.count, str(uuid.uuid4())
    ctx.log.info("pipeline %s: started, %d step(s)", name, total)
    rows, status, saved, began, at = [], "ok", None, time.monotonic(), now()
    for group in pipeline.grouped(planned.steps, lambda p: p.step):
        jobs = _jobs(group, before)
        rows += [job.row for job in jobs]
        if status != "ok":
            continue
        at_once = group[0].step.parallel and len(jobs) > 1
        for part in [jobs] if at_once else [[job] for job in jobs]:
            _give_files(ctx, run, part)
            asked = {job.board for job in part if run.yes or job.board in run.in_use}
            run.in_use -= asked  # asked about, stopped or waiting: a new one is a new question

            def do(ctx, job):
                _do(ctx, run, name, run_id, total, job, saved, job.board in asked)

            if at_once:
                _do_at_once(ctx, part, do)
            else:
                do(ctx, part[0])
            status = _status(part)
            if status != "ok":
                break
        saved = [file for job in jobs for file in job.saved] or saved
    ctx.log.info("pipeline %s: %s", name, status)
    result = {"pipeline": name, "status": status, "seconds": round(time.monotonic() - began), "steps": rows}
    act_pipeline_history.add(ctx, result, at, run_id, parent,
                             run.kept.name if run.kept is not None and parent is None else None)
    return result, saved or []


def _kept_steps(result):
    """The steps of a run as run.json has them: every one, those of the pipelines it ran too, with their place."""
    return [{"place": place, "kind": row["kind"], "name": row["name"], "variant": row["variant"], "board": row["board"],
             "result": row["status"], "seconds": row["seconds"], "log": row["log"], "build": row["build"]}
            for place, row in numbered(result["steps"])]


def check_tag(tag):
    """The warnings of the tag of a run ("" and None: none): a name git would not take; a control character in it is
    an error (familiar.archive.tags)."""
    return tags.check(tag) if tag else []


def run(ctx, planned, yes=False, tag=None, auto_archive=False):
    """Run a planned pipeline, after the questions about trust and one about its boards (none without a board); a
    folder of the archive that cannot be used is asked about once, before (actions.act_archive.check). tag: of the
    run and of every build it keeps ("": none); its warnings are said, not asked about. auto_archive: the run is
    copied to the archive at its end, whatever the result (actions.act_pipeline_archive).
    {"pipeline", "status", "seconds", "steps"}; status: "ok", or how the step that ended it did ("failed", "stopped",
    "interrupted"); a step has a row for each of its boards, the ones after the end with the status "not run". The steps
    of a group have the same number; inner: the rows of the pipeline a step has run."""
    proj, name = act_config.need_project(ctx), planned.pipeline.name
    tag = tag or None
    for warning in check_tag(tag):
        ctx.ui.notice(warning)
        ctx.log.warning("archive: %s", warning)
    if planned.problems:
        raise FamiliarError(f"pipeline {name} did not start: {'; '.join(planned.problems)} "
                            f"(the whole list: familiar pipeline run {name} --dry-run)")
    if not proj.workdir.is_dir():
        raise ConfigError(f"{proj.path}: workdir {proj.workdir} is not a folder")
    act_config.ensure_trusted(ctx, proj, yes)
    act_config.ensure_pipelines_trusted(ctx, proj, yes)
    keep = act_archive.check(ctx, f"pipeline {name}", yes, "it")
    warnings, in_use = _warnings(ctx, proj, planned)
    if any(p.targets for p in planned.leaves):
        if not ctx.ui.confirm(f"Run pipeline {name}?", lines(_data(ctx, planned)) + warnings, yes):
            ctx.log.info("not done: pipeline %s (the user said no)", name)
            raise FamiliarError("nothing was done")
    kept = act_pipeline_archive.start(ctx, name) if keep else None
    result = None
    try:
        result = _run(ctx, _Run(proj, yes, in_use, kept, tag), planned)[0]
    finally:
        if kept is not None:  # also of a run that ended with an error of familiar: what it did is there
            act_pipeline_archive.finish(ctx, name, kept, result, _kept_steps(result) if result else [], tag,
                                        auto_archive)
    return result


def summary(result):
    """The result of run as lines to read: how it ended, then a line for each step and board."""
    table = []
    for place, row in numbered(result["steps"]):
        what = pipeline.label(row["kind"], row["name"], row["variant"])
        table.append((f"{'   ' * place.count('.')}{place}. {what}", row["board"] or "", row["status"],
                      "" if row["seconds"] is None else seconds_text(row["seconds"])))
    widths = [max(len(line[column]) for line in table) for column in range(4)]
    found = [f"pipeline {result['pipeline']}: {result['status']}, {seconds_text(result['seconds'])}"]
    for what, board_name, status, took in table:
        cells = [f"{what:<{widths[0]}}"] + ([f"{board_name:<{widths[1]}}"] if widths[1] else [])
        found.append("  " + "  ".join(cells + [f"{status:<{widths[2]}}", f"{took:>{widths[3]}}"]).rstrip())
    return found
