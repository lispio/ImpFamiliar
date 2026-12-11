# SPDX-License-Identifier: Apache-2.0
"""The pipelines of the project configuration (familiar.pipeline): their list, what one would run on which boards, and
running it.

A run asks once, before its first step: with the whole list, the boards that are missing, and what happens to the ones
that are not. Then the steps go one after another; the first that does not end well ends the pipeline."""

import time
from dataclasses import dataclass, replace
from pathlib import Path

from .. import boards, pick, pipeline, profiles, project, runner
from ..errors import ConfigError, FamiliarError, UsageError
from ..journal import now
from ..template import expand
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
        return [f"step {n}, {s.step.label()}: {s.problem}" for n, s in enumerate(self.steps, 1) if s.problem]


def _of(ctx, proj):
    """{name: pipeline.Pipeline} of the project, {} without a file of them; a warning when it names another project."""
    problem = pipeline.name_problem(proj)
    if problem:
        ctx.ui.notice(f"warning: {problem}")
    return proj.pipelines.by_name if proj.pipelines else {}


def list_all(ctx):
    """The pipelines of the project: name, help, the steps in a few words each, the last run (None: none yet)."""
    found, latest = _of(ctx, config.need_project(ctx)), pipeline_history.latest(ctx)
    rows = []
    for p in found.values():
        last = latest.get(p.name)
        rows.append({"name": p.name, "help": p.help, "steps": [s.label() for s in p.steps],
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


def _ends(proj, step):
    endless = step.kind == "monitor" or (step.kind == "run" and proj.commands[step.name].endless)
    return step.duration is not None or not endless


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
    elif len(targets) > 1 and not _ends(proj, step):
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
    for number, step in enumerate(found.steps, 1):
        try:
            commands, problem = _commands(ctx, proj, step), None
        except FamiliarError as e:  # a script that is not there
            commands, problem = [], str(e)
        steps.append({"number": number, **_step_data(step), "steps": commands, "problem": problem})
    return {"name": found.name, "help": found.help, "file": str(proj.pipelines.path), "steps": steps}


def _step_data(step):
    """What a step says, as data."""
    return {"kind": step.kind, "name": step.name, "variant": step.variant, "role": step.role, "extra": step.extra,
            "reset": step.reset, "duration": step.duration, "save": step.save}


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
    return Planned(found, tuple(steps))


def dry_run(ctx, planned):
    """What would run, as data; nothing runs."""
    ctx.log.info("dry run: pipeline %s", planned.pipeline.name)
    return _data(ctx, planned)


def _data(ctx, planned):
    steps = []
    for number, p in enumerate(planned.steps, 1):
        steps.append({
            "number": number, **_step_data(p.step), "steps": p.commands,
            "boards": [{"board": t.board.name, "port": t.port.device, "steps": p.by_board[t.board.name]}
                       for t in p.targets],
            "not_connected": list(p.missing), "problem": p.problem})
    return {"pipeline": planned.pipeline.name, "workdir": str(ctx.project.workdir), "steps": steps,
            "problems": planned.problems}


def heading(step):
    """"monitor, reset, 20s, saved  on role sample": a step of dry_run or details in one line."""
    marks = [mark for mark, on in (("reset", step["reset"]), (step["duration"], step["duration"]),
                                   ("saved", step["save"])) if on]
    what = " ".join(p for p in (None if step["kind"] == "run" else step["kind"], step["name"], step["variant"]) if p)
    where = f"  on role {step['role']}{' (also extra)' if step['extra'] else ''}" if step["role"] else ""
    return f"{', '.join([what] + marks)}{where}"


def lines(data):
    """The result of dry_run as lines to read."""
    count = len(data["steps"])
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
        for port in boards.scan():
            if port.serial == target.port.serial if target.port.serial else port.device == target.port.device:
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
    endless = step.kind == "monitor" or (step.kind == "run" and proj.commands[step.name].endless)
    if endless and status == ("stopped" if step.duration else "interrupted"):
        return "ok"  # its only way to end: the time, or the user at the last step
    return status


def _save_path(ctx, step, target):
    """A new file for the output of a step, named as --save does it."""
    kind = None if step.kind == "run" else step.kind
    name = Path(step.name).stem if step.kind == "script" else step.name
    return str(running.save_path(ctx, (kind, name, step.variant, target.board.name if target else None), ""))


def run(ctx, planned, yes=False):
    """Run a planned pipeline, after the questions about trust and one about its boards (none without a board).
    {"pipeline", "status", "seconds", "steps"}; status: "ok", or how the step that ended it did ("failed", "stopped",
    "interrupted"); a step has a row for each of its boards, the ones after the end with the status "not run"."""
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
    total = len(planned.steps)
    ctx.log.info("pipeline %s: started, %d step(s)", name, total)
    rows, status, saved, began, at = [], "ok", None, time.monotonic(), now()
    for number, p in enumerate(planned.steps, 1):
        files = []
        for target in p.targets or (None,):
            board_name = target.board.name if target else None
            row = {"number": number, "kind": p.step.kind, "name": p.step.name, "variant": p.step.variant,
                   "board": board_name, "status": "not run", "seconds": None, "saved": None}
            rows.append(row)
            if status != "ok":
                continue
            what = p.step.label() + (f" on {board_name}" if board_name else "")
            ctx.ui.notice(f"[{number}/{total}] {what}")
            save, clock = None, time.monotonic()
            try:
                save = _save_path(ctx, p.step, target) if p.step.save else None
                ended = _run_step(ctx, proj, name, p.step, target, saved, save, yes or board_name in in_use)
            except KeyboardInterrupt:  # between the programs: they have their own
                ended = "interrupted"
            except FamiliarError as e:
                ctx.ui.notice(f"{what}: {e}")
                ctx.log.debug("pipeline %s: step %d: %s", name, number, e)
                ended = "failed"
            if save and Path(save).is_file():  # also of a step that failed: the reason may be in it
                row["saved"] = save
                files.append(save)
            in_use.discard(board_name)  # asked about and stopped: a new one is a new question
            row.update(status=ended, seconds=round(time.monotonic() - clock))
            ctx.log.info("pipeline %s: step %d of %d, %s: %s", name, number, total, what, ended)
            if ended != "ok":
                status = "failed" if ended == "disconnected" else ended
        saved = files or saved
    ctx.log.info("pipeline %s: %s", name, status)
    result = {"pipeline": name, "status": status, "seconds": round(time.monotonic() - began), "steps": rows}
    pipeline_history.add(ctx, result, at)
    return result


def summary(result):
    """The result of run as lines to read: how it ended, then a line for each step and board."""
    table = []
    for row in result["steps"]:
        what = " ".join(p for p in (None if row["kind"] == "run" else row["kind"], row["name"], row["variant"]) if p)
        table.append((f"{row['number']}. {what}", row["board"] or "", row["status"],
                      "" if row["seconds"] is None else seconds_text(row["seconds"])))
    widths = [max(len(line[column]) for line in table) for column in range(4)]
    found = [f"pipeline {result['pipeline']}: {result['status']}, {seconds_text(result['seconds'])}"]
    for what, board_name, status, took in table:
        cells = [f"{what:<{widths[0]}}"] + ([f"{board_name:<{widths[1]}}"] if widths[1] else [])
        found.append("  " + "  ".join(cells + [f"{status:<{widths[2]}}", f"{took:>{widths[3]}}"]).rstrip())
    return found
