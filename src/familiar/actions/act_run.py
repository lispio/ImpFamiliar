# SPDX-License-Identifier: Apache-2.0
"""familiar run: the commands of the project configuration, with their variants, builds and boards."""

import os
from dataclasses import dataclass

from ..archive import tags
from ..boards import inventory
from ..config import profiles
from ..project import fill, model
from ..common import paths, runner
from ..common.errors import ConfigError, FamiliarError, UsageError
from . import act_archive, act_board, act_config, act_history, act_output, act_running


OTHER = "other"  # the group of the commands without one, when others have one


def _row(proj, command):
    return {"name": command.name, "help": command.help, "variant": command.variant, "group": command.group,
            "board": command.board, "role": command.role, "tools": list(command.tools), "args": command.args,
            "paths": [{"name": name, "path": str(proj.paths[name]), "from": proj.paths_from[name],
                       "exists": proj.paths[name].is_dir()} for name in fill.paths_used(proj, command)]}


def commands(ctx):
    """The commands of the project: name, help, the set of variants it needs, its group (None: not given), whether
    it runs on a board, whether it takes arguments after -- (args), and the paths it uses: where they are, which
    place gives them (default, project, profile, --path), whether the folder is there."""
    proj = act_config.need_project(ctx)
    return [_row(proj, c) for c in proj.commands.values()]


def command(ctx, name):
    """One command as commands gives it, with its steps as written in the file (the values not filled in)."""
    proj = act_config.need_project(ctx)
    found = act_output.command_of(proj, name)
    return dict(_row(proj, found), steps=[fill.show(step) for step in found.steps])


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
        path = fill.output_path(proj, command, variant)
        built = os.path.lexists(path)
        if built_only and not built:
            continue
        rows.append({"name": variant.name, "help": variant.help,
                     "built": act_output.time_text(path.lstat().st_mtime) if built else None,
                     "size": paths.size(path) if built else None, **_tools(command, variant)})
    return rows


def _tools(command, variant):
    """programmer: the tools the build of the variant is flashed with; fits: one of them is a tool of the command."""
    return {"programmer": list(variant.programmer), "fits": fill.fits_variant(command, variant)}


def not_with(command, programmer):
    """"stlink: not with west, jlink": why a variant flashed with programmer does not fit the command."""
    return f"{', '.join(programmer)}: not with {', '.join(command.tools)}"


def unfit(ctx, name, board=None, tools=(), variant=None):
    """Why the command name does not fit the board (its name and tools) or the build of the variant (its name), in
    a few words; "" when it fits. Said, never hidden: a run asks with the warnings of warnings_of."""
    proj = act_config.need_project(ctx)
    command = act_output.command_of(proj, name)
    why = []
    if board and not fill.fits_board(command, tools):
        why.append(f"needs {', '.join(command.tools)}; {board} uses {', '.join(tools)}")
    chosen = proj.variants[command.variant].get(variant) if command.variant and variant else None
    if chosen is not None and not fill.fits_variant(command, chosen):
        why.append(not_with(command, chosen.programmer))
    return "; ".join(why)


def variants(ctx, name, built_only=False):
    """The variants of a command, as (command, kind, rows). kind: "none" (it takes no variant), "built" (it makes
    an output: built time and size, or None), "ready" (it needs a file: the variants where it is there) or "all".
    Every row has programmer and fits (_tools)."""
    proj = act_config.need_project(ctx)
    command = act_output.command_of(proj, name)
    if built_only and command.output is None:
        raise UsageError(f"command '{name}' has no output, so nothing is built by it (--built)")
    if command.variant is None:
        return command, "none", []
    if command.output is not None and command.needs is None:
        return command, "built", _built_rows(proj, command, built_only)
    if command.needs is not None:
        return command, "ready", [{"name": v.name, "help": v.help, "made": act_output.time_text(made),
                                   **_tools(command, v)} for v, made in fill.ready(proj, command)]
    return command, "all", [{"name": v.name, "help": v.help, **_tools(command, v)}
                            for v in proj.variants[command.variant].values()]


@dataclass(frozen=True)
class Planned:
    """One run of a command: what runs, in which variant, on which board (None: not a board command)."""

    command: model.CommandDef
    variant: model.Variant | None
    target: object  # pick.Target or None
    steps: list
    label: str  # the command and its variant, for messages and the log
    shown: list | None = None  # the steps for a person to read, when they differ: {probe}, not the identifier
    build: object = None  # act_archive.Kept: the build of the archive it flashes ({file} is its copy), or None
    tag: str | None = None  # the tag of the build it keeps (--tag), or None
    tag_warnings: tuple = ()  # the tag is not a name git takes
    for_board: str | None = None  # the board of the collection the build it keeps is for (--for), or None
    for_warnings: tuple = ()  # the build is for a role the board does not have


def _variant_for(ctx, proj, command, name):
    """The variant of a run; for a command with needs and no variant given: the only one ready, or a choice."""
    if name or command.variant is None or command.needs is None:
        return fill.choose_variant(proj, command, name)
    found = fill.ready(proj, command)
    if not found:
        raise UsageError(f"nothing ready for '{command.name}': it needs {command.needs}")
    if len(found) == 1:
        ctx.ui.notice(f"{command.name}: {found[0][0].name} (the only one ready)")
        return found[0][0]
    options = [f"{v.name}  made {act_output.time_text(made)}" for v, made in found]
    index = ctx.ui.choose(f"Which one for '{command.name}'?", options, f"give it: familiar run {command.name} VARIANT")
    return found[index][0]


def check_args(proj, command):
    """The command takes arguments after -- (args = true), or a UsageError."""
    if not command.args:
        raise UsageError(f"command '{command.name}' takes no arguments after -- (args = true in {proj.path.name})")


def plan(ctx, name, variant=None, board_name=None, role=None, port=None, extra=None, also_extra=False, build=None,
         tag=None, for_board=None):
    """What a run of the command would run: the variant (asked for when several are ready), the board, every value
    filled in; extra: the arguments after -- (None: there was no --); also_extra: --extra; build: the build of the
    archive to flash (act_archive.Kept), whose variant it runs in, with its copy as {file}; tag: the tag of the build
    it keeps (only a command that keeps one; "": none); for_board: the board of the collection the build it keeps is
    for (only a command that keeps one and works on no board). Nothing runs yet."""
    proj = act_config.need_project(ctx)
    command = act_output.command_of(proj, name)
    tag = tag or None
    if tag is not None and (build is not None or not act_archive.keeps(command)):
        raise UsageError(f"--tag is for a command that keeps its build (archive_flash or archive_info); "
                         f"'{command.name}' keeps none")
    tag_warnings = tuple(tags.check(tag)) if tag else ()
    for_board = for_board or None
    if for_board is not None:
        if build is not None or not act_archive.keeps(command):
            raise UsageError(f"--for is for a command that keeps its build (archive_flash or archive_info); "
                             f"'{command.name}' keeps none")
        if command.board:
            raise UsageError(f"command '{command.name}' works on a board: its build is of the board it runs on; "
                             "give that one with --board")
        if for_board not in inventory.load():
            raise UsageError(f"no board '{for_board}' in the collection; see: familiar board list")
    if build is not None:
        variant = build.record.get("variant")
    chosen = _variant_for(ctx, proj, command, variant)
    on_board = act_board.target(ctx, command, board_name, role, port, also_extra)
    if extra is not None:
        check_args(proj, command)
    file = build.file if build else None
    steps = fill.resolve(proj, command, chosen, on_board.values() if on_board else None, extra, file)
    shown = (fill.resolve(proj, command, chosen, on_board.values(shown=not ctx.debug), extra, file) if on_board
             else steps)
    label = " ".join(p for p in (command.name, chosen.name if chosen else None) if p)
    if build is not None:
        label += f" (build {build.id})"
    for_warnings = _for_warnings(ctx, command, chosen, for_board) if for_board else ()
    return Planned(command, chosen, on_board, steps, label, shown, build, tag, tag_warnings, for_board, for_warnings)


def _built(command, variant):
    """What has the role, in a warning: the build of the variant, or the command without one."""
    return f"The build {variant.name}" if variant else f"The command {command.name}"


def _for_warnings(ctx, command, variant, board):
    """The build is for a role the board of --for does not have: said, as on a flash."""
    build_role = fill.role_of(command, variant)
    main, extra = profiles.roles(ctx.profile).get(board), profiles.extra_roles(ctx.profile).get(board, [])
    if not build_role or build_role in (main, *extra):
        return ()
    has = f"is {main}" if main else "has no role"
    return (f"{_built(command, variant)} is for {build_role}, the board {board} {has}"
            f"{''.join(f' +{r}' for r in extra)}.",)


def dry_run(ctx, planned):
    """What would run, as data; nothing runs."""
    ctx.log.info("dry run: %s", planned.label)
    on_board, kept = planned.target, planned.build
    return {"command": planned.command.name, "variant": planned.variant.name if planned.variant else None,
            "workdir": str(ctx.project.workdir), "shell": planned.command.shell, "steps": planned.shown,
            "board": on_board.describe() if on_board else None, "build": kept.id if kept else None,
            "file": str(kept.file) if kept else None, "tag": planned.tag, "for": planned.for_board,
            "warnings": (list(kept.warnings) if kept else []) + list(planned.tag_warnings)
            + list(planned.for_warnings)}


def _maker_hint(proj, path):
    """The command whose output holds this path, as a hint how to make it."""
    for command in proj.commands.values():
        for variant in fill.variants_of(proj, command):
            made = fill.output_path(proj, command, variant)
            if made is not None and (made == path or made in path.parents):
                return f"; make it with: familiar run {command.name}{' ' + variant.name if variant else ''}"
    return ""


def warnings_of(ctx, command, variant, on_board):
    """What the user must know before the command touches the board."""
    warnings = [command.interrupts] if command.interrupts else []
    warnings += act_board.which_board_warnings(ctx, command, on_board)
    build_role = fill.role_of(command, variant)
    if build_role and build_role not in (on_board.main, *on_board.extra_roles):
        extra = "".join(f" +{r}" for r in on_board.extra_roles)
        has = f"is {on_board.main}" if on_board.main else "has no role"
        warnings.append(f"{_built(command, variant)} is for {build_role}, this board {has}{extra}.")
    return warnings + act_board.tool_warnings(command, variant, on_board.board)


def run(ctx, planned, save=None, duration=None, duration_text=None, yes=False, pipeline=None, run_folder=None,
        log=None, built=None):
    """Run a planned command: the file it needs must be there, the project trusted, and what it does to a board
    said and agreed to first; save: the file of --save ("" for a new one, None without); pipeline: the name of the
    one it is a step of, which has asked about the trust, the archive and the board before its first step. A command
    with archive_flash or archive_info keeps its build in the archive, whatever the result (actions.act_archive);
    in a pipeline in the folder of its run (run_folder; None: the run is not kept, nor the build). One that flashes
    a build of the archive (planned.build) keeps none, and its warnings are asked about first. log: the log of the
    step of a pipeline, open, which gets the output too; built: a list the ID of the build kept is added to. The
    runner.Result."""
    proj = act_config.need_project(ctx)
    command, variant, on_board, kept = planned.command, planned.variant, planned.target, planned.build
    if not proj.workdir.is_dir():
        raise ConfigError(f"{proj.path}: workdir {proj.workdir} is not a folder")
    needed = kept.file if kept else fill.needs_path(proj, command, variant)
    if needed is not None and not needed.is_file():
        raise UsageError(f"{act_output.shown(proj, needed)} does not exist{'' if kept else _maker_hint(proj, needed)}")
    if pipeline is None:
        act_config.ensure_trusted(ctx, proj, yes)
    from_archive = list(kept.warnings) if kept else []
    for warning in from_archive:
        ctx.log.warning("archive: %s", warning)
    for warning in planned.tag_warnings + planned.for_warnings:  # said, not asked about: nothing touches a board
        ctx.ui.notice(warning)
        ctx.log.warning("archive: %s", warning)
    keep = kept is None and act_archive.keeps(command) and (
        act_archive.check(ctx, planned.label, yes) if pipeline is None else run_folder is not None)
    if on_board is None and from_archive:
        if not ctx.ui.confirm(f"Run {planned.label} all the same?", from_archive, yes):
            ctx.log.info("not done: %s (the user said no)", planned.label)
            raise FamiliarError("nothing was done")
    if on_board is not None:
        warnings = from_archive + (warnings_of(ctx, command, variant, on_board) if pipeline is None else [])
        act_board.before_board(ctx, on_board, planned.label, warnings, yes)
        ctx.log.info("%s: %s on %s", "user action" if command.interrupts else "board", planned.label,
                     on_board.describe())
        if on_board.board is not None:
            ctx.log.debug("board %s: id %s", on_board.board.name, on_board.board.id)
    board_name = None
    if on_board is not None:
        place = on_board.port.device.rsplit("/", 1)[-1].replace(":", "-")
        board_name = on_board.board.name if on_board.board else place
    save_file = act_running.open_save(ctx, (command.name, variant.name if variant else None, board_name), save,
                                      duration, command.endless)
    steps = planned.steps  # never planned.shown
    build = result = None
    try:
        build = act_archive.start(ctx, planned, run_folder if pipeline else None) if keep else None
        if build is not None and built is not None:
            built.append(build.name)
        ctx.log.info("run: %s (%d step%s)%s", planned.label, len(steps), "" if len(steps) == 1 else "s",
                     ", from the archive" if kept else "")
        if kept:
            ctx.log.debug("archive: %s", kept.file)
        what = {"command": command.name, "variant": variant.name if variant else None,
                "kept": build.name if build else None, "pipeline": pipeline}
        with act_history.use(ctx, "run", on_board, build=kept.id if kept else None, **what) as outcome, \
                act_history.built(ctx, planned.for_board if build else None, **what) as made:
            result = runner.run(steps, proj.workdir, command.shell, command.low_priority,
                                act_archive.output(save_file, build, log), duration, ctx.ui.output, ctx.ui.stop,
                                ctx.ui.direct)
            outcome.update(result=result.status, exit_code=result.code)
            made.update(result=result.status, exit_code=result.code)
    finally:
        if save_file is not None:
            save_file.close()
        if build is not None and result is None:  # it could not be started: kept all the same
            act_archive.finish(ctx, planned, build, None)
    act_running.finish(ctx, "run", planned.label, result, len(steps), duration_text)
    if build is not None:
        act_archive.finish(ctx, planned, build, result)
    return result
