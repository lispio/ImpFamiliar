# SPDX-License-Identifier: Apache-2.0
"""The pipelines of the project configuration (familiar.pipeline): their list, what one would run on which boards, and
running it.

A run asks once, before its first step: with the whole list, the boards that are missing, and what happens to the ones
that are not. Then the steps go one after another; the first that does not end well ends the pipeline.

What is parallel in a step (its boards, the steps of its group) works at once, each in a thread with a Ui of its own
(ui.PartUi). One that fails does not stop the others: a flash that is cut off may leave a board without its program."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from pathlib import Path

from .. import boards, pick, pipeline, profiles, project, runner
from ..errors import ConfigError, FamiliarError, UsageError
from ..journal import now
from ..template import expand
from ..ui import PartUi
from . import board, config, monitor, pipeline_history, running, script
from . import run as command_run
from .pipeline_history import seconds_text

PORT_WAIT_S = 10  # how long a board may be away between two steps: after a flash it connects again
POLL_S = 0.2


@dataclass(frozen=True)
class PlannedStep:
    """A step with its boards. commands: what it runs when it is not on a board, else by board: {name: commands}."""

    step: object  # pipeline.Step
    commands: list
    targets: tuple = ()  # pick.Target: the connected boards it works on
    missing: tuple = ()  # the names of the boards with its role that are not connected
    by_board: dict = None
    problem: str | None = None  # why it cannot run


@dataclass(frozen=True)
class Planned:
    pipeline: object  # pipeline.Pipeline
    steps: tuple  # of PlannedStep

    @property
    def problems(self):
        return [f"step {s.step.number}, {s.step.label()}: {s.problem}" for s in self.steps if s.problem]


def _of(ctx, proj):
    """{name: pipeline.Pipeline} of the project, {} without a file of them; a warning when it names another project."""
    problem = pipeline.name_problem(proj)
    if problem:
        ctx.ui.notice(f"warning: {problem}")
    return proj.pipelines.by_name if proj.pipelines else {}


def list_all(ctx):
    """The pipelines of the project: name, help, the steps in a few words each (a group: "flash a + flash b"), the
    last run (None: none yet)."""
    found, latest = _of(ctx, config.need_project(ctx)), pipeline_history.latest(ctx)
    rows = []
    for p in found.values():
        last = latest.get(p.name)
        rows.append({"name": p.name, "help": p.help, 
                     "steps": [" + ".join(s.label() for s in group) for group in pipeline.grouped(p.steps)],
                     "last_run": last and {key: last[key] for key in ("time", "result", "seconds")}})
    return rows


def _find(ctx, proj, name):
    if proj.pipelines is None:
        raise UsageError(f'{proj.path.name} names no file of pipelines: pipelines = "pipelines.toml" in [project]')
    found = _of(ctx, proj)
    if name not in found:
        known = f" (pipelines: {', '.join(found)})" if found else ""
        raise UsageError(f"no pipeline '{name}' in {proj.pipelines.path.name}{known}")
    return found[name]


def _fits(name, step, roles, extra):
    """Whether the board has the role of the step: as its main one, or as an extra one with extra = true."""
    return roles.get(name) == step.role or (step.extra and step.role in extra.get(name, []))


def _connected(ctx, collection, wanted):
    """{name of a board: its port}. wanted: the names the pipeline may use. A board that does not present itself is
    asked about once, not at every step; only when it may be one of those."""
    known_types, found, unsure = board.types(ctx), {}, []
    for port in boards.scan():
        known = boards.board_of(port, collection)
        if known is not None:
            found[known.name] = port
        else:
            unsure.append(port)
    for port in unsure:
        names = [b.name for b in boards.candidates(port, collection, known_types)
                 if b.name in wanted and b.name not in found]
        if not names:
            continue
        index = ctx.ui.choose(f"Which board is on {port.device}? (it does not present itself)",
                              names + ["none of these"], "run the steps one by one, with --board NAME")
        if index < len(names):
            found[names[index]] = port
    return found


def _command(proj, step):
    """(the command of a step with run, its variant or None); (None, None) for the other steps."""
    command = proj.commands[step.name] if step.kind == "run" else None
    return command, project.choose_variant(proj, command, step.variant) if command else None


def _arguments(proj, step, saved=None):
    """The arguments of a step, every value filled in (None: not given). saved: the files {saved} stands for; None:
    not known yet, so it stays as it is."""
    if step.args is None:
        return None
    values, found = project.values_for(proj, *_command(proj, step)), []
    for argument in step.args:
        if argument == pipeline.SAVED:
            found += [argument] if saved is None else saved
        else:
            found.append(expand(argument, values))
    return found


def _commands(ctx, proj, step, target=None, saved=None):
    """What a step runs, every value filled in; [] for the monitor."""
    if step.kind == "monitor":
        return []
    args = _arguments(proj, step, saved)
    if step.kind == "script":
        return [script.plan(ctx, step.name, args).step]
    command, variant = _command(proj, step)
    values = target.values() if target else None
    if target is None and step.role:  # not known which board: its values stay as they are written
        values = {"port": "{port}", "board": "{board}", "role": step.role}
    return project.resolve(proj, command, variant, values, args)


def _endless(proj, step):
    """The step never ends by itself: the monitor, or a command with endless = true."""
    return step.kind == "monitor" or (step.kind == "run" and proj.commands[step.name].endless)


def _plan_on_boards(ctx, proj, step, collection, connected, roles, extra):
    fitting = [b for b in collection.values() if _fits(b.name, step, roles, extra)]
    targets = tuple(pick.Target(connected[b.name], b, step.role, roles.get(b.name), tuple(extra.get(b.name, [])))
                    for b in fitting if b.name in connected)
    missing = tuple(b.name for b in fitting if b.name not in connected)
    problem = None
    if not targets:
        problem = f"no connected board with the role {step.role}"
        if not step.extra and any(step.role in extra.get(name, []) for name in connected):
            problem += " as its main one (extra = true: also as an extra one)"
    elif len(targets) > 1 and step.duration is None and _endless(proj, step) and not step.parallel:
        problem = f"it never ends by itself, so it needs a duration to go on to the next of {len(targets)} boards"
    elif step.reset:
        try:
            for target in targets:
                board.reset_of(ctx, target)
        except UsageError as e:
            problem = str(e)
    return PlannedStep(step, [], targets, missing, {t.board.name: _commands(ctx, proj, step, t) for t in targets},
                       problem)


def details(ctx, name):
    """A pipeline as it is written, with what each step runs; no board is looked for (that is plan)."""
    proj = config.need_project(ctx)
    found = _find(ctx, proj, name)
    steps = []
    for step in found.steps:
        try:
            commands, problem = _commands(ctx, proj, step), None
        except FamiliarError as e:  # a script that is not there
            commands, problem = [], str(e)
        steps.append({**_step_data(step), "steps": commands, "problem": problem})
    return {"name": found.name, "help": found.help, "file": str(proj.pipelines.path), "steps": steps}


def _step_data(step):
    """What a step says, as data."""
    return {"number": step.number, "kind": step.kind, "name": step.name, "variant": step.variant, "role": step.role,
            "extra": step.extra,
            "reset": step.reset, "duration": step.duration, "save": step.save, "parallel": step.parallel,
            "delay": step.delay}


def _same_board(steps):
    """The planned steps, with a problem where two steps of a group are on the same board: one program at a time can
    use its port."""
    checked = []
    for group in pipeline.grouped(steps, lambda p: p.step):
        used = {}  # board: the step of this group that has it
        for p in group:
            twice = next((t.board.name for t in p.targets if t.board.name in used), None)
            if twice is not None and p.problem is None:
                p = replace(p, problem=f"board {twice} is also in {used[twice]} of the same parallel group")
            used.update((t.board.name, p.step.label()) for t in p.targets)
            checked.append(p)
    return tuple(checked)


def plan(ctx, name):
    """What the pipeline would run and on which boards (Planned); nothing runs. What keeps it from running is in its
    problems, so the whole list can be shown all the same."""
    proj = config.need_project(ctx)
    found = _find(ctx, proj, name)
    collection, roles, extra = boards.load(), profiles.roles(ctx.profile), profiles.extra_roles(ctx.profile)
    on_board = [s for s in found.steps if s.role]
    wanted = {b for b in collection if any(_fits(b, s, roles, extra) for s in on_board)}
    connected = _connected(ctx, collection, wanted) if on_board else {}
    steps = []
    for step in found.steps:
        if step.role:
            steps.append(_plan_on_boards(ctx, proj, step, collection, connected, roles, extra))
            continue
        try:
            steps.append(PlannedStep(step, _commands(ctx, proj, step)))
        except FamiliarError as e:  # a script that is not there
            steps.append(PlannedStep(step, [], problem=str(e)))
    return Planned(found, _same_board(steps))


def dry_run(ctx, planned):
    """What would run, as data; nothing runs."""
    ctx.log.info("dry run: pipeline %s", planned.pipeline.name)
    return _data(ctx, planned)


def _data(ctx, planned):
    steps = []
    for p in planned.steps:
        steps.append({
            **_step_data(p.step), "steps": p.commands,
            "boards": [{"board": t.board.name, "port": t.port.device, "steps": p.by_board[t.board.name]}
                       for t in p.targets],
            "not_connected": list(p.missing), "problem": p.problem})
    return {"pipeline": planned.pipeline.name, "workdir": str(ctx.project.workdir), "steps": steps,
            "problems": planned.problems}


def heading(step):
    """"monitor, at once, after 5s, reset, 20s, saved  on role sample": a step of dry_run or details in one line."""
    marks = [mark for mark, on in (("at once", step["parallel"]), (f"after {step['delay']}", step["delay"]),
                                   ("reset", step["reset"]), (step["duration"], step["duration"]),
                                   ("saved", step["save"])) if on]
    what = pipeline.label(step["kind"], step["name"], step["variant"])
    where = f"  on role {step['role']}{' (also extra)' if step['extra'] else ''}" if step["role"] else ""
    return f"{', '.join([what] + marks)}{where}"


def lines(data):
    """The result of dry_run as lines to read."""
    count = data["steps"][-1]["number"]
    found = [f"pipeline {data['pipeline']}, {count} step{'' if count == 1 else 's'}, in {data['workdir']}:"]
    for step in data["steps"]:
        found.append(f"{step['number']}. {heading(step)}")
        found += [f"     {project.show(command)}" for command in step["steps"]]
        for row in step["boards"]:
            found.append(f"     {row['board']}  {row['port']}")
            found += [f"       {project.show(command)}" for command in row["steps"]]
        found += [f"     {name}  not connected: skipped" for name in step["not_connected"]]
        if step["problem"]:
            found.append(f"     problem: {step['problem']}")
    return found


# --- running ----------------------------------------------------------------------------------------------------

def _warnings(ctx, proj, planned):
    """(lines about what happens to each board, the names of the boards whose port is used now by something that will
    be stopped); an error when a port is used by what familiar does not stop."""
    lines, in_use = [], set()
    for p in planned.steps:
        for target in p.targets:
            if p.step.kind == "monitor":
                found = monitor.reset_warnings(board.reset_of(ctx, target) if p.step.reset else None)
            else:
                found = command_run.warnings_of(*_command(proj, p.step), target)
            _, _, port_warnings = board.port_state(ctx, target)
            if port_warnings:
                in_use.add(target.board.name)
            lines += [line for line in board.warning_lines(target, found + port_warnings) if line not in lines]
    return lines, in_use


def _port_now(ctx, target):
    """The port of the board now: after a flash it may connect again, on another one. A board that does not present
    itself: the same port. None when it does not come back in time, or the user stops the pipeline."""
    deadline = time.monotonic() + PORT_WAIT_S
    while not ctx.ui.stop.is_set():
        port = boards.find_again(target.port)
        if port is not None:
            return port
        if time.monotonic() >= deadline:
            return None
        time.sleep(POLL_S)
    return None


def _run_step(ctx, proj, name, step, target, saved, save, yes):
    """Run a step (on one board, when it has boards); how it ended: "ok", "failed", "stopped" (it took longer than its
    duration), "interrupted" or "disconnected". name: of the pipeline; saved: the files for {saved}; save: its own
    file or None."""
    if target is not None:
        port = _port_now(ctx, target)
        if port is None:
            if ctx.ui.stop.is_set():
                return "interrupted"
            raise FamiliarError(f"board {target.board.name} is not connected any more")
        target = replace(target, port=port)
    duration = runner.parse_duration(step.duration) if step.duration else None
    if step.kind == "monitor":
        status = monitor.watch(ctx, reset=step.reset, save=save, duration=duration, duration_text=step.duration,
                               yes=yes, chosen=target, pipeline=name)
    elif step.kind == "script":
        status = script.run(ctx, script.plan(ctx, step.name, _arguments(proj, step, saved)), save, duration,
                            step.duration).status
    else:
        planned = command_run.Planned(*_command(proj, step), target, _commands(ctx, proj, step, target, saved),
                                      step.label())
        status = command_run.run(ctx, planned, save, duration, step.duration, yes, pipeline=name).status
    if _endless(proj, step) and status == ("stopped" if step.duration else "interrupted"):
        return "ok"  # its only way to end: the time, or the user at the last step
    return status


def _save_path(ctx, step, target, taken):
    """A new file for the output of a step, named as --save does it; taken: the files of those that start with it."""
    kind = None if step.kind == "run" else step.kind
    name = Path(step.name).stem if step.kind == "script" else step.name
    return str(running.save_path(ctx, (kind, name, step.variant, target.board.name if target else None), "", taken))


@dataclass
class _Job:
    """A step on one of its boards (target None: not on a board): what is run at a time."""

    step: object  # pipeline.Step
    target: object
    row: dict  # of the result
    save: str | None = None
    first: bool = True  # of its step: the one that waits for delay

    @property
    def board(self):
        return self.target.board.name if self.target else None

    @property
    def what(self):
        return self.step.label() + (f" on {self.board}" if self.board else "")


def _jobs(group):
    """The jobs of the planned steps of a group."""
    jobs = []
    for p in group:
        for n, target in enumerate(p.targets or (None,)):
            row = {"number": p.step.number, "kind": p.step.kind, "name": p.step.name, "variant": p.step.variant,
                   "board": target.board.name if target else None, "status": "not run", "seconds": None, "saved": None}
            jobs.append(_Job(p.step, target, row, first=n == 0 or p.step.parallel))
    return jobs


def _give_files(ctx, jobs):
    """A file for each job that saves; just before they start, as the time is in its name."""
    taken = []
    for job in jobs:
        if job.step.save:
            job.save = _save_path(ctx, job.step, job.target, taken)
            taken.append(job.save)


def _do(ctx, proj, name, total, job, saved, yes):
    """Wait for the delay of a job and run it; its row says how it ended. yes: its question was asked before."""
    clock = time.monotonic()
    try:
        if job.step.delay and job.first:
            ctx.ui.notice(f"waiting {job.step.delay} before {job.what}")
            if ctx.ui.stop.wait(runner.parse_duration(job.step.delay)):
                job.row["status"] = "interrupted"
                return
            clock = time.monotonic()
        ctx.ui.notice(f"[{job.step.number}/{total}] {job.what}")
        ended = _run_step(ctx, proj, name, job.step, job.target, saved, job.save, yes)
    except KeyboardInterrupt:  # between the programs: they have their own
        ended = "interrupted"
    except FamiliarError as e:
        ctx.ui.notice(f"{job.what}: {e}")
        ctx.log.debug("pipeline %s: step %d: %s", name, job.step.number, e)
        ended = "failed"
    if job.save and Path(job.save).is_file():  # also of a step that failed: the reason may be in it
        job.row["saved"] = job.save
    job.row.update(status=ended, seconds=round(time.monotonic() - clock))
    ctx.log.info("pipeline %s: step %d of %d, %s: %s", name, job.step.number, total, job.what, ended)


def _do_at_once(ctx, jobs, do):
    """do(ctx, job) for all the jobs at once, each with a Ui of its own; Ctrl+C stops them all, as a stop of the view
    does. Returns when all of them have ended."""
    names, lock = [job.board or job.step.label() for job in jobs], threading.Lock()
    width = max(map(len, names))

    def work(job, name):
        ui = PartUi(ctx.ui, f"{name:<{width}}", lock)
        try:
            do(replace(ctx, ui=ui), job)
        finally:
            ui.output.close()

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


def run(ctx, planned, yes=False):
    """Run a planned pipeline, after the questions about trust and one about its boards (none without a board).
    {"pipeline", "status", "seconds", "steps"}; status: "ok", or how the step that ended it did ("failed", "stopped",
    "interrupted"); a step has a row for each of its boards, the ones after the end with the status "not run". The steps
    of a group have the same number."""
    proj, name = config.need_project(ctx), planned.pipeline.name
    if planned.problems:
        raise FamiliarError(f"pipeline {name} did not start: {'; '.join(planned.problems)} "
                            f"(the whole list: familiar pipeline run {name} --dry-run)")
    if not proj.workdir.is_dir():
        raise ConfigError(f"{proj.path}: workdir {proj.workdir} is not a folder")
    config.ensure_trusted(ctx, proj, yes)
    config.ensure_pipelines_trusted(ctx, proj, yes)
    warnings, in_use = _warnings(ctx, proj, planned)
    if any(p.targets for p in planned.steps):
        if not ctx.ui.confirm(f"Run pipeline {name}?", lines(_data(ctx, planned)) + warnings, yes):
            ctx.log.info("not done: pipeline %s (the user said no)", name)
            raise FamiliarError("nothing was done")
    total = planned.pipeline.count
    ctx.log.info("pipeline %s: started, %d step(s)", name, total)
    rows, status, saved, began, at = [], "ok", None, time.monotonic(), now()
    for group in pipeline.grouped(planned.steps, lambda p: p.step):
        jobs = _jobs(group)
        rows += [job.row for job in jobs]
        if status != "ok":
            continue
        at_once = group[0].step.parallel and len(jobs) > 1
        for part in [jobs] if at_once else [[job] for job in jobs]:
            _give_files(ctx, part)
            asked = {job.board for job in part if yes or job.board in in_use}
            in_use -= asked  # asked about, stopped or waiting: a new one is a new question

            def do(ctx, job):
                _do(ctx, proj, name, total, job, saved, job.board in asked)

            if at_once:
                _do_at_once(ctx, part, do)
            else:
                do(ctx, part[0])
            status = _status(part)
            if status != "ok":
                break
        saved = [job.row["saved"] for job in jobs if job.row["saved"]] or saved
    ctx.log.info("pipeline %s: %s", name, status)
    result = {"pipeline": name, "status": status, "seconds": round(time.monotonic() - began), "steps": rows}
    pipeline_history.add(ctx, result, at)
    return result


def summary(result):
    """The result of run as lines to read: how it ended, then a line for each step and board."""
    table = []
    for row in result["steps"]:
        what = pipeline.label(row["kind"], row["name"], row["variant"])
        table.append((f"{row['number']}. {what}", row["board"] or "", row["status"],
                      "" if row["seconds"] is None else seconds_text(row["seconds"])))
    widths = [max(len(line[column]) for line in table) for column in range(4)]
    found = [f"pipeline {result['pipeline']}: {result['status']}, {seconds_text(result['seconds'])}"]
    for what, board_name, status, took in table:
        cells = [f"{what:<{widths[0]}}"] + ([f"{board_name:<{widths[1]}}"] if widths[1] else [])
        found.append("  " + "  ".join(cells + [f"{status:<{widths[2]}}", f"{took:>{widths[3]}}"]).rstrip())
    return found
