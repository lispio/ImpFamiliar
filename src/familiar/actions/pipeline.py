# SPDX-License-Identifier: Apache-2.0
"""The pipelines of the project configuration (familiar.pipeline): their list, and what one would run, on which
boards."""

from dataclasses import dataclass

from .. import boards, pick, pipeline, profiles, project
from ..errors import FamiliarError, UsageError
from ..template import expand
from . import board, config, script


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
    """The pipelines of the project: name, help, the steps in a few words each."""
    found = _of(ctx, config.need_project(ctx))
    return [{"name": p.name, "help": p.help, "steps": [s.label() for s in p.steps]} for p in found.values()]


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


def _commands(ctx, proj, step, target=None):
    """What a step runs, every value filled in; [] for the monitor."""
    if step.kind == "monitor":
        return []
    command = proj.commands[step.name] if step.kind == "run" else None
    variant = project.choose_variant(proj, command, step.variant) if command else None
    args = step.args
    if args is not None:
        values = project.values_for(proj, command, variant)
        args = [expand(argument, values) for argument in args]
    if command is None:
        return [script.plan(ctx, step.name, args).step]
    return project.resolve(proj, command, variant, target.values() if target else None, args)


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
    steps = []
    for number, p in enumerate(planned.steps, 1):
        s = p.step
        steps.append({
            "number": number, "kind": s.kind, "name": s.name, "variant": s.variant, "role": s.role, "extra": s.extra,
            "reset": s.reset, "duration": s.duration, "save": s.save, "steps": p.commands,
            "boards": [{"board": t.board.name, "port": t.port.device, "steps": p.by_board[t.board.name]}
                       for t in p.targets],
            "not_connected": list(p.missing), "problem": p.problem})
    return {"pipeline": planned.pipeline.name, "workdir": str(ctx.project.workdir), "steps": steps,
            "problems": planned.problems}


def _heading(step):
    """"3. monitor, reset, 20s, saved  on role sample"."""
    marks = [mark for mark, on in (("reset", step["reset"]), (step["duration"], step["duration"]),
                                   ("saved", step["save"])) if on]
    what = " ".join(p for p in (None if step["kind"] == "run" else step["kind"], step["name"], step["variant"]) if p)
    where = f"  on role {step['role']}{' (also extra)' if step['extra'] else ''}" if step["role"] else ""
    return f"{step['number']}. {', '.join([what] + marks)}{where}"


def lines(data):
    """The result of dry_run as lines to read."""
    count = len(data["steps"])
    found = [f"pipeline {data['pipeline']}, {count} step{'' if count == 1 else 's'}, in {data['workdir']}:"]
    for step in data["steps"]:
        found.append(_heading(step))
        found += [f"     {project.show(command)}" for command in step["steps"]]
        for row in step["boards"]:
            found.append(f"     {row['board']}  {row['port']}")
            found += [f"       {project.show(command)}" for command in row["steps"]]
        found += [f"     {name}  not connected: skipped" for name in step["not_connected"]]
        if step["problem"]:
            found.append(f"     problem: {step['problem']}")
    return found
