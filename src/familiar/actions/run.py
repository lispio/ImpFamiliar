# SPDX-License-Identifier: Apache-2.0
"""familiar run: the commands of the project configuration, with their variants, builds and boards."""

import os
from dataclasses import dataclass

from .. import project
from ..common import runner
from ..common.errors import ConfigError, UsageError
from . import board, config, history, output, running


OTHER = "other"  # the group of the commands without one, when others have one


def _row(proj, command):
    return {"name": command.name, "help": command.help, "variant": command.variant, "group": command.group,
            "board": command.board, "args": command.args,
            "paths": [{"name": name, "path": str(proj.paths[name]), "from": proj.paths_from[name],
                       "exists": proj.paths[name].is_dir()} for name in project.paths_used(proj, command)]}


def commands(ctx):
    """The commands of the project: name, help, the set of variants it needs, its group (None: not given), whether
    it runs on a board, whether it takes arguments after -- (args), and the paths it uses: where they are, which
    place gives them (default, project, profile, --path), whether the folder is there."""
    proj = config.need_project(ctx)
    return [_row(proj, c) for c in proj.commands.values()]


def command(ctx, name):
    """One command as commands gives it, with its steps as written in the file (the values not filled in)."""
    proj = config.need_project(ctx)
    found = output.command_of(proj, name)
    return dict(_row(proj, found), steps=[project.show(step) for step in found.steps])


def grouped(rows):
    """The rows of commands by group: [(group, rows)], the groups in the order they first come, OTHER last; one
    (None, rows) when no command has a group."""
    if not any(r["group"] for r in rows):
        return [(None, rows)] if rows else []
    groups = {}
    for r in rows:
        groups.setdefault(r["group"] or OTHER, []).append(r)
    if OTHER in groups:
        groups[OTHER] = groups.pop(OTHER)
    return list(groups.items())


def _built_rows(proj, command, built_only):
    rows = []
    for variant in proj.variants[command.variant].values():
        path = project.output_path(proj, command, variant)
        built = os.path.lexists(path)
        if built_only and not built:
            continue
        rows.append({"name": variant.name, "help": variant.help,
                     "built": output.time_text(path.lstat().st_mtime) if built else None,
                     "size": output.size(path) if built else None})
    return rows


def variants(ctx, name, built_only=False):
    """The variants of a command, as (command, kind, rows). kind: "none" (it takes no variant), "built" (it makes
    an output: built time and size, or None), "ready" (it needs a file: the variants where it is there) or "all"."""
    proj = config.need_project(ctx)
    command = output.command_of(proj, name)
    if built_only and command.output is None:
        raise UsageError(f"command '{name}' has no output, so nothing is built by it (--built)")
    if command.variant is None:
        return command, "none", []
    if command.output is not None and command.needs is None:
        return command, "built", _built_rows(proj, command, built_only)
    if command.needs is not None:
        return command, "ready", [{"name": v.name, "help": v.help, "made": output.time_text(made)}
                                  for v, made in project.ready(proj, command)]
    return command, "all", [{"name": v.name, "help": v.help} for v in proj.variants[command.variant].values()]


@dataclass(frozen=True)
class Planned:
    """One run of a command: what runs, in which variant, on which board (None: not a board command)."""

    command: project.CommandDef
    variant: project.Variant | None
    target: object  # pick.Target or None
    steps: list
    label: str  # the command and its variant, for messages and the log
    shown: list | None = None  # the steps for a person to read, when they differ: {probe}, not the identifier


def _variant_for(ctx, proj, command, name):
    """The variant of a run; for a command with needs and no variant given: the only one ready, or a choice."""
    if name or command.variant is None or command.needs is None:
        return project.choose_variant(proj, command, name)
    found = project.ready(proj, command)
    if not found:
        raise UsageError(f"nothing ready for '{command.name}': it needs {command.needs}")
    if len(found) == 1:
        ctx.ui.notice(f"{command.name}: {found[0][0].name} (the only one ready)")
        return found[0][0]
    options = [f"{v.name}  made {output.time_text(made)}" for v, made in found]
    index = ctx.ui.choose(f"Which one for '{command.name}'?", options, f"give it: familiar run {command.name} VARIANT")
    return found[index][0]


def check_args(proj, command):
    """The command takes arguments after -- (args = true), or a UsageError."""
    if not command.args:
        raise UsageError(f"command '{command.name}' takes no arguments after -- (args = true in {proj.path.name})")


def plan(ctx, name, variant=None, board_name=None, role=None, port=None, extra=None, also_extra=False):
    """What a run of the command would run: the variant (asked for when several are ready), the board, every value
    filled in; extra: the arguments after -- (None: there was no --); also_extra: --extra. Nothing runs yet."""
    proj = config.need_project(ctx)
    command = output.command_of(proj, name)
    chosen = _variant_for(ctx, proj, command, variant)
    on_board = board.target(ctx, command, board_name, role, port, also_extra)
    if extra is not None:
        check_args(proj, command)
    steps = project.resolve(proj, command, chosen, on_board.values() if on_board else None, extra)
    shown = project.resolve(proj, command, chosen, on_board.values(shown=not ctx.debug), extra) if on_board else steps
    label = " ".join(p for p in (command.name, chosen.name if chosen else None) if p)
    return Planned(command, chosen, on_board, steps, label, shown)


def dry_run(ctx, planned):
    """What would run, as data; nothing runs."""
    ctx.log.info("dry run: %s", planned.label)
    on_board = planned.target
    return {"command": planned.command.name, "variant": planned.variant.name if planned.variant else None,
            "workdir": str(ctx.project.workdir), "shell": planned.command.shell, "steps": planned.shown,
            "board": on_board.describe() if on_board else None}


def _maker_hint(proj, path):
    """The command whose output holds this path, as a hint how to make it."""
    for command in proj.commands.values():
        for variant in project.variants_of(proj, command):
            made = project.output_path(proj, command, variant)
            if made is not None and (made == path or made in path.parents):
                return f"; make it with: familiar run {command.name}{' ' + variant.name if variant else ''}"
    return ""


def warnings_of(ctx, command, variant, on_board):
    """What the user must know before the command touches the board."""
    warnings = [command.interrupts] if command.interrupts else []
    warnings += board.which_board_warnings(ctx, command, on_board)
    build_role = variant.values.get("role") if variant else None
    if build_role and build_role not in (on_board.main, *on_board.extra_roles):
        extra = "".join(f" +{r}" for r in on_board.extra_roles)
        has = f"is {on_board.main}" if on_board.main else "has no role"
        warnings.append(f"The build {variant.name} is for {build_role}, this board {has}{extra}.")
    return warnings


def run(ctx, planned, save=None, duration=None, duration_text=None, yes=False, pipeline=None):
    """Run a planned command: the file it needs must be there, the project trusted, and what it does to a board
    said and agreed to first; save: the file of --save ("" for a new one, None without); pipeline: the name of the
    one it is a step of, which has asked about the trust and the board before its first step. The runner.Result."""
    proj = config.need_project(ctx)
    command, variant, on_board = planned.command, planned.variant, planned.target
    if not proj.workdir.is_dir():
        raise ConfigError(f"{proj.path}: workdir {proj.workdir} is not a folder")
    needed = project.needs_path(proj, command, variant)
    if needed is not None and not needed.is_file():
        raise UsageError(f"{output.shown(proj, needed)} does not exist{_maker_hint(proj, needed)}")
    if pipeline is None:
        config.ensure_trusted(ctx, proj, yes)
    if on_board is not None:
        warnings = warnings_of(ctx, command, variant, on_board) if pipeline is None else []
        board.before_board(ctx, on_board, planned.label, warnings, yes)
        ctx.log.info("%s: %s on %s", "user action" if command.interrupts else "board", planned.label,
                     on_board.describe())
        if on_board.board is not None:
            ctx.log.debug("board %s: id %s", on_board.board.name, on_board.board.id)
    board_name = None
    if on_board is not None:
        place = on_board.port.device.rsplit("/", 1)[-1].replace(":", "-")
        board_name = on_board.board.name if on_board.board else place
    save_file = running.open_save(ctx, (command.name, variant.name if variant else None, board_name), save, duration,
                                  command.endless)
    steps = planned.steps  # never planned.shown
    ctx.log.info("run: %s (%d step%s)", planned.label, len(steps), "" if len(steps) == 1 else "s")
    try:
        with history.use(ctx, "run", on_board, command=command.name,
                         variant=variant.name if variant else None, pipeline=pipeline) as outcome:
            result = runner.run(steps, proj.workdir, command.shell, command.low_priority, save_file, duration,
                                ctx.ui.output, ctx.ui.stop, ctx.ui.direct)
            outcome.update(result=result.status, exit_code=result.code)
    finally:
        if save_file is not None:
            save_file.close()
    running.finish(ctx, "run", planned.label, result, len(steps), duration_text)
    return result
