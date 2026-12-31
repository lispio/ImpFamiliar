# SPDX-License-Identifier: Apache-2.0
"""What a pipeline would run and on which boards (plan), a dry run, and both as lines to read; nothing runs here."""

from dataclasses import dataclass, replace

from ...boards import inventory, pick, usb
from ...common.errors import FamiliarError, UsageError
from ...common.template import expand
from ...config import profiles
from ...project import fill, pipeline
from .. import act_board, act_config, act_script


@dataclass(frozen=True)
class PlannedStep:
    """A step with its boards. commands: what it runs when it is not on a board, else by board: {name: commands}."""

    step: object  # pipeline.Step
    commands: list
    targets: tuple = ()  # pick.Target: the connected boards it works on
    missing: tuple = ()  # the names of the boards with its role that are not connected
    by_board: dict = None
    problem: str | None = None  # why it cannot run
    inner: object = None  # Planned, of a step that runs a pipeline
    warnings: dict = None  # by board: {name: [warnings]}, the tools of the board and of the variant (not problems)

    @property
    def boards(self):
        """The names of the boards it works on, also those of the pipeline it runs."""
        return [name for p in self.inner.steps for name in p.boards] if self.inner else [
            t.board.name for t in self.targets]


@dataclass(frozen=True)
class Planned:
    """A pipeline with what each of its steps would run, and where: it starts only without problems."""

    pipeline: object  # pipeline.Pipeline
    steps: tuple  # of PlannedStep

    @property
    def problems(self):
        return [f"step {s.step.number}, {s.step.label()}: {s.problem}" for s in self.steps if s.problem]

    @property
    def leaves(self):
        """The PlannedSteps without those that run a pipeline, and with the steps of these in their places."""
        return [leaf for p in self.steps for leaf in (p.inner.leaves if p.inner else [p])]


def _of(ctx, proj):
    """{name: pipeline.Pipeline} of the project, {} without a file of them; a warning when it names another project."""
    problem = pipeline.name_problem(proj)
    if problem:
        ctx.ui.notice(f"warning: {problem}")
    return proj.pipelines.by_name if proj.pipelines else {}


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
    """{name of a board: its ports}. wanted: the names the pipeline may use. A board
    that does not present itself is asked about once, not at every step; only when it may be one of those."""
    known_types, found, unsure = act_board.types(ctx), {}, []
    for ports in usb.connected(known_types, collection):
        known = usb.board_of(ports[0], collection)
        if known is not None:
            found[known.name] = ports
        else:
            unsure.append(ports)
    for ports in unsure:
        port = ports[0]
        names = [b.name for b in usb.candidates(port, collection, known_types)
                 if b.name in wanted and b.name not in found]
        if not names:
            continue
        index = ctx.ui.choose(f"Which board is on {port.device}? (it does not present itself)",
                              names + ["none of these"], "run the steps one by one, with --board NAME")
        if index < len(names):
            found[names[index]] = ports
    return found


def _command(proj, step):
    """(the command of a step with run, its variant or None); (None, None) for the other steps."""
    command = proj.commands[step.name] if step.kind == "run" else None
    return command, fill.choose_variant(proj, command, step.variant) if command else None


def _arguments(proj, step, saved=None):
    """The arguments of a step, every value filled in (None: not given). saved: the files {saved} stands for; None:
    not known yet, so it stays as it is."""
    if step.args is None:
        return None
    values, found = fill.values_for(proj, *_command(proj, step)), []
    for argument in step.args:
        if argument == pipeline.SAVED:
            found += [argument] if saved is None else saved
        else:
            found.append(expand(argument, values))
    return found


def _commands(ctx, proj, step, target=None, saved=None, shown=False):
    """What a step runs, every value filled in; [] for the monitor and for a pipeline, which has steps of its own.
    shown: for a person to read, so {probe} and not the identifier."""
    if step.kind in ("monitor", "pipeline"):
        return []
    args = _arguments(proj, step, saved)
    if step.kind == "script":
        return [act_script.plan(ctx, step.name, args).step]
    command, variant = _command(proj, step)
    values = target.values(shown) if target else None
    if target is None and step.role:  # not known which board: its values stay as they are written
        values = {"port": "{port}", "board": "{board}", "role": step.role, "probe": "{probe}"}
    return fill.resolve(proj, command, variant, values, args)


def _endless(proj, step):
    """The step never ends by itself: the monitor, or a command with endless = true."""
    return step.kind == "monitor" or (step.kind == "run" and proj.commands[step.name].endless)


def _plan_on_boards(ctx, proj, step, collection, connected, roles, extra):
    """The PlannedStep of a step on a board: the boards that fit it, or why it cannot run."""
    fitting = [b for b in collection.values() if _fits(b.name, step, roles, extra)]
    known_types, command = act_board.types(ctx), proj.commands[step.name] if step.kind == "run" else None
    on_port = command is None or fill.uses(command, "port")  # None: the monitor
    ports = {b.name: usb.monitor_port(connected[b.name], b, known_types) for b in fitting if b.name in connected}
    no_port = [usb.why_no_port(connected[b.name], b, known_types)[0] for b in fitting
               if on_port and b.name in ports and ports[b.name] is None]
    targets = tuple(pick.Target(ports[b.name] or connected[b.name][0], b, step.role, roles.get(b.name),
                                tuple(extra.get(b.name, [])), usb.main_device(connected[b.name]))
                    for b in fitting if b.name in connected)
    missing = tuple(b.name for b in fitting if b.name not in connected)
    no_probe = [why for why in (act_board.no_probe(command, t) for t in targets) if why] if command else []
    problem = None
    if not targets:
        problem = f"no connected board with the role {step.role}"
        if not step.extra and any(step.role in extra.get(name, []) for name in connected):
            problem += " as its main one (extra = true: also as an extra one)"
    elif no_port or no_probe:
        problem = "; ".join(no_port + no_probe)
    elif len(targets) > 1 and step.duration is None and _endless(proj, step) and not step.parallel:
        problem = f"it never ends by itself, so it needs a duration to go on to the next of {len(targets)} boards"
    elif step.reset:
        try:
            for target in targets:
                act_board.reset_of(ctx, target)
        except UsageError as e:
            problem = str(e)
    commands = {t.board.name: _commands(ctx, proj, step, t, shown=not ctx.debug) for t in targets}
    warnings = {t.board.name: act_board.tool_warnings(*_command(proj, step), t.board) if command else []
                for t in targets}
    return PlannedStep(step, [], targets, missing, commands, problem, warnings=warnings)


def _step_data(step):
    """What a step says, as data."""
    return {"number": step.number, "kind": step.kind, "name": step.name, "variant": step.variant, "role": step.role,
            "extra": step.extra, "reset": step.reset, "duration": step.duration, "save": step.save,
            "parallel": step.parallel, "delay": step.delay}


def numbered(rows, before=""):
    """[(its place, the row), ...] of the steps of details, dry_run or run, those of the pipelines they run under them:
    ("2", ...), ("2.1", ...)."""
    found = []
    for row in rows:
        place = f"{before}{row['number']}"
        found += [(place, row)] + numbered(row["inner"] or [], f"{place}.")
    return found


def _same_board(steps):
    """The planned steps, with a problem where two steps of a group are on the same board: one program at a time can
    use its port."""
    checked = []
    for group in pipeline.grouped(steps, lambda p: p.step):
        used = {}  # board: the step of this group that has it
        for p in group:
            twice = next((name for name in p.boards if name in used), None)
            if twice is not None and p.problem is None:
                p = replace(p, problem=f"board {twice} is also in {used[twice]} of the same parallel group")
            used.update((name, p.step.label()) for name in p.boards)
            checked.append(p)
    return tuple(checked)


def plan(ctx, name):
    """What the pipeline would run and on which boards (Planned); nothing runs. What keeps it from running is in its
    problems, so the whole list can be shown all the same."""
    proj = act_config.need_project(ctx)
    found = _find(ctx, proj, name)
    collection, roles, extra = inventory.load(), profiles.roles(ctx.profile), profiles.extra_roles(ctx.profile)
    on_board = [s for s in pipeline.leaves(found.steps) if s.role]
    wanted = {b for b in collection if any(_fits(b, s, roles, extra) for s in on_board)}
    connected = _connected(ctx, collection, wanted) if on_board else {}

    def planned(step):
        if step.inner:
            inner = Planned(step.inner, _same_board([planned(s) for s in step.inner.steps]))
            return PlannedStep(step, [], problem="; ".join(inner.problems) or None, inner=inner)
        if step.role:
            return _plan_on_boards(ctx, proj, step, collection, connected, roles, extra)
        try:
            return PlannedStep(step, _commands(ctx, proj, step))
        except FamiliarError as e:  # a script that is not there
            return PlannedStep(step, [], problem=str(e))

    return Planned(found, _same_board([planned(step) for step in found.steps]))


def dry_run(ctx, planned):
    """What would run, as data; nothing runs."""
    ctx.log.info("dry run: pipeline %s", planned.pipeline.name)
    return _data(ctx, planned)


def _planned_rows(planned):
    return [{**_step_data(p.step), "steps": p.commands,
             "boards": [{"board": t.board.name, "port": t.port.device, "steps": p.by_board[t.board.name],
                         "warnings": (p.warnings or {}).get(t.board.name, [])} for t in p.targets],
             "not_connected": list(p.missing), "problem": p.problem,
             "inner": _planned_rows(p.inner) if p.inner else None} for p in planned.steps]


def _data(ctx, planned):
    return {"pipeline": planned.pipeline.name, "workdir": str(ctx.project.workdir), "steps": _planned_rows(planned),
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
    for place, step in numbered(data["steps"]):
        indent = "   " * place.count(".")
        found.append(f"{indent}{place}. {heading(step)}")
        found += [f"{indent}     {fill.show(command)}" for command in step["steps"]]
        for row in step["boards"]:
            found.append(f"{indent}     {row['board']}  {row['port']}")
            found += [f"{indent}       {fill.show(command)}" for command in row["steps"]]
            found += [f"{indent}       warning: {warning}" for warning in row["warnings"]]
        found += [f"{indent}     {name}  not connected: skipped" for name in step["not_connected"]]
        if step["problem"] and not any(row["problem"] for row in step["inner"] or []):  # else it is under that one
            found.append(f"{indent}     problem: {step['problem']}")
    return found
