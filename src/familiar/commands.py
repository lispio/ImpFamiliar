# SPDX-License-Identifier: Apache-2.0
"""The built-in commands: profiles, the configuration, the doctor, running the project's commands and boards."""

import dataclasses
from pathlib import Path

from . import actions, boards, monitor, project, runner
from .spec import Command, Param
from .errors import EXIT_FAILED, EXIT_INTERRUPTED, EXIT_STOPPED, FamiliarError, UsageError

GROUPS = {
    "profile": "manage the profiles (one set of configuration per project)",
    "config": "inspect and trust the configuration",
    "board": "the boards: connected ports, your collection, their types and roles",
    "output": "the folders the project's commands make (builds): list and remove them",
    "script": "the scripts of the project: list them, run one",
}


def profile_list(ctx, args):
    rows = actions.profile.list_all(ctx)
    lines = []
    for row in rows:
        line = f"{'*' if row['active'] else ' '} {row['name']}"
        if row["project"]:
            line += f"  (project: {row['project']})"
        lines.append(line)
    ctx.emit(rows, "\n".join(lines))


def profile_create(ctx, args):
    data = actions.profile.create(ctx, args.name, args.project, args.project_config)
    ctx.emit(data, f"profile '{data['name']}' created: {data['file']}")


def profile_show(ctx, args):
    row = actions.profile.show(ctx, args.name)
    text = [f"profile: {row['name']}{' (active)' if row['active'] else ''}", f"file:    {row['file']}",
            f"project: {row['project'] or '-'}", f"config:  {row['config'] or '-'}"]
    ctx.emit(row, "\n".join(text))


def config_check(ctx, args):
    data = actions.config.check(ctx)
    text = [
        f"profile:        {data['profile']} (chosen by {data['chosen_by']})",
        f"profile file:   {data['profile_file']}",
        f"user config:    {data['user_config'] or 'none, defaults used'}",
        f"project config: {data['project_config'] or 'none found (familiar.toml here or above, or --config FILE)'}",
    ]
    if data["project_config"]:
        trusted = data["project_trusted"]
        text.append(f"trusted:        {'yes' if trusted else 'no (asked before the first run; familiar config trust)'}")
        for name, entry in data["paths"].items():
            text.append(f"path {name + ':':<10}{entry['path']} (from {entry['from']})")
    text.append("configuration OK")
    ctx.emit(data, "\n".join(text))


def doctor_command(ctx, args):
    found = actions.doctor.check(ctx)
    problems = sum(f.status == "problem" for f in found)
    warnings = sum(f.status == "warning" for f in found)
    lines = [f"{f.status:<8} {f.message}" + (f"; {f.hint}" if f.hint and f.status != "ok" else "") for f in found]
    if problems or warnings:
        lines.append(f"{problems + warnings} to look at: {problems} problem(s), {warnings} warning(s)")
    else:
        lines.append("all OK")
    ctx.emit([dataclasses.asdict(f) for f in found], "\n".join(lines))
    return EXIT_FAILED if problems else None


def config_trust(ctx, args):
    data, already = actions.config.trust(ctx, args.yes)
    ctx.emit(data, f"{data['file']} is trusted {'already' if already else 'now'}")


_EXIT_CODES = {"failed": EXIT_FAILED, "stopped": EXIT_STOPPED, "interrupted": EXIT_INTERRUPTED}


def _exit_code(result):
    """The exit code of a run (runner.Result): None when it ended well."""
    return _EXIT_CODES.get(result.status)


def _columns(rows, *parts, strip=True):
    """Lines of rows: the name, padded to the longest, then the other parts (each a function of the row)."""
    width = max((len(r["name"]) for r in rows), default=0)
    lines = ("  ".join([f"{r['name']:<{width}}"] + [part(r) for part in parts]) for r in rows)
    return "\n".join(line.rstrip() if strip else line for line in lines)


def _list(ctx, name, built_only=False):
    if name is None:
        rows = actions.run.commands(ctx)
        ctx.emit(rows, _columns(rows, lambda r: r["help"], strip=False) or "no commands")
        return
    command, kind, rows = actions.run.variants(ctx, name, built_only)
    if kind == "none":
        ctx.emit(rows, f"command '{name}' takes no variant")
    elif kind == "built":
        states = {r["name"]: f"built {r['built']}  {actions.output.mib(r['size'])}" if r["built"] else "-"
                  for r in rows}
        state_width = max((len(s) for s in states.values()), default=0)
        text = _columns(rows, lambda r: f"{states[r['name']]:<{state_width}}", lambda r: r["help"])
        ctx.emit(rows, text or f"nothing built for '{command.name}'")
    elif kind == "ready":
        text = _columns(rows, lambda r: f"made {r['made']}", lambda r: r["help"])
        ctx.emit(rows, text or f"nothing ready for '{name}': it needs {command.needs}")
    else:
        ctx.emit(rows, _columns(rows, lambda r: r["help"], strip=False))


def run(ctx, args):
    actions.config.need_project(ctx)
    if args.built and args.name is None:
        raise UsageError("--built needs a command: familiar run COMMAND --built")
    if args.list or args.built or args.name is None:
        _list(ctx, args.name, args.built)
        return
    planned = actions.run.plan(ctx, args.name, args.variant, args.board, args.role, args.port, args.extra)
    if args.dry_run:
        data = actions.run.dry_run(ctx, planned)
        board = f" (board: {data['board']})" if data["board"] else ""
        ctx.emit(data, "\n".join([f"in {data['workdir']}{board}:"] + [f"  {project.show(s)}" for s in data["steps"]]))
        return
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    return _exit_code(actions.run.run(ctx, planned, args.save, duration, args.duration, args.yes))


# --- scripts ----------------------------------------------------------------------------------------------------

def script_list(ctx, args):
    rows, folder = actions.script.list_all(ctx)
    width = max((len(r["name"]) for r in rows), default=0)
    text = "\n".join(f"{r['name']:<{width}}  {r['help']}".rstrip() for r in rows)
    ctx.emit(rows, text or f"no scripts in {folder}")


def script_run(ctx, args):
    planned = actions.script.plan(ctx, args.name, args.extra)
    if args.dry_run:
        ctx.emit({"script": planned.path.name, "workdir": str(planned.cwd), "steps": [planned.step]},
                 f"in {planned.cwd}:\n  {project.show(planned.step)}")
        return None
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    return _exit_code(actions.script.run(ctx, planned, args.save, duration, args.duration))


# --- outputs ----------------------------------------------------------------------------------------------------

def _json_rows(rows):
    return [dict(r, path=str(r["path"])) for r in rows]


def output_list(ctx, args):
    proj = actions.config.need_project(ctx)
    rows = actions.output.list_all(ctx, args.command)
    ctx.emit(_json_rows(rows), "\n".join(actions.output.line(proj, r) for r in rows) or "no outputs")


def output_remove(ctx, args):
    proj = actions.config.need_project(ctx)
    rows = actions.output.plan_remove(ctx, args.command, args.variants, args.all)
    if not rows:
        ctx.emit([], "nothing to remove")
        return
    total = actions.output.mib(sum(r["size"] for r in rows))
    if args.dry_run:
        listing = "\n".join(actions.output.line(proj, r) for r in rows)
        ctx.emit(_json_rows(rows), f"{listing}\nwould remove {len(rows)} folder(s), {total}")
        return
    actions.output.remove(ctx, rows, args.yes)
    ctx.emit(_json_rows(rows), f"removed {len(rows)} folder(s), {total}")


# --- boards -----------------------------------------------------------------------------------------------------

def _port_line(row):
    where = f"{row['port']}:"
    if row["board"]:
        role = f", role {row['role']}" if row["role"] else ""
        return f"{where} {row['board']} ({row['type']}{role})"
    maker = f" ({row['manufacturer']})" if row["manufacturer"] else ""
    types = f", type {' or '.join(row['types'])}" if row["types"] else ", no board type for it"
    if row["id"] is not None:
        return (f"{where} unknown board{maker}{types}, id {row['id']}; "
                f"add it: familiar board add NAME --port {row['port']}")
    if row["candidates"]:
        return f"{where} one of {', '.join(row['candidates'])}{types} (it does not present itself)"
    return f"{where} unknown board{maker}{types} (it does not present itself); see: familiar board types"


def board_list(ctx, args):
    rows = actions.board.list_all(ctx, args.all)
    lines = [_port_line(r) for r in rows if r["port"]] or ["no USB serial port connected"]
    for row in rows:
        if row["port"] is None:
            role = f", role {row['role']}" if row["role"] else ""
            lines.append(f"not connected: {row['board']} ({row['type']}{role})")
    ctx.emit(rows, "\n".join(lines))


def board_types(ctx, args):
    rows = actions.board.type_rows(ctx)
    lines = []
    for r in rows:
        lines.append(f"{r['name']}  {r['vid']}:{r['pid']}  id: {r['id']}  ({r['source']})  {r['help']}".rstrip())
        if r["id_hint"]:
            lines.append(f"    read the id: {r['id_hint']}")
    if not rows:
        lines.append(f"no board types: write them in {boards.types_path()} (or [[types]] in the project)")
    ctx.emit(rows, "\n".join(lines))


def board_add(ctx, args):
    data = actions.board.add(ctx, args.name, args.port, args.type, args.id)
    ctx.emit(data, f"board '{data['name']}' added ({data['type']}); its role in this project: familiar board role "
                   f"{data['name']} ROLE")


def board_rename(ctx, args):
    data = actions.board.rename(ctx, args.old, args.new)
    ctx.emit(data, f"board '{data['old']}' is now '{data['new']}' (its roles in every profile too)")


def board_remove(ctx, args):
    data = actions.board.remove(ctx, args.name, args.yes)
    ctx.emit(data, f"board '{data['name']}' removed")


def board_role(ctx, args):
    data = actions.board.set_role(ctx, args.name, args.role, args.clear)
    if data["role"] is None:
        ctx.emit(data, f"board '{data['name']}' has no role in profile {ctx.profile}")
    else:
        ctx.emit(data, f"board '{data['name']}' is {data['role']} in profile {ctx.profile}")


def board_identify(ctx, args):
    port = actions.board.find_port(args.port)
    board_type = actions.board.type_for(actions.board.types(ctx), port, args.type)
    if not board_type.read_id:
        hint = f"; read it by hand: {board_type.id_hint.replace('{port}', port.device)}" if board_type.id_hint else ""
        raise UsageError(f"type '{board_type.name}' has no read_id{hint}")
    step = [a.replace("{port}", port.device) for a in board_type.read_id]  # {port} is its only value
    known = boards.board_of(port, boards.load())
    who = f"board {known.name}" if known else port.describe()
    effect = ("The board resets: what runs on it stops, e.g. a test or a monitor." if board_type.read_id_resets
              else "The port is used for a moment: close other programs on it first, e.g. a monitor.")
    details = [f"familiar: this runs: {project.show(step)}", f"familiar: {effect}"]
    if not ctx.ui.confirm(f"Read the identifier of the {who}?", details, args.yes):
        ctx.log.info("identify not done: %s (the user said no)", who)
        raise FamiliarError("nothing was done")
    ctx.log.info("user action: read the identifier of the %s (%s)%s", who, board_type.name,
                 ", the board resets" if board_type.read_id_resets else "")
    result = runner.run([step], Path.cwd())
    if result.status != "ok":
        ctx.log.info("identify: %s: %s, exit code %s", who, result.status, result.code)
        return {"failed": EXIT_FAILED, "interrupted": EXIT_INTERRUPTED}.get(result.status, EXIT_FAILED)
    ctx.log.info("identify: %s: done", who)
    ctx.ui.notice(f"add it: familiar board add NAME --port {port.device} --type {board_type.name} --id ID")


def board_monitor(ctx, args):
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    if args.baud < 1:
        raise UsageError("--baud must be a positive number, e.g. 115200")
    target = actions.board.target(ctx, None, args.board, args.role, args.port)
    reset = _reset_of(ctx, target) if args.reset else None
    warnings = []
    if reset == "rts":
        warnings.append("--reset: familiar restarts the board right after it opens the port: what runs on the "
                        "board stops, and the monitor shows its start from the first line.")
    elif reset is not None:
        warnings.append(f"--reset: familiar restarts the board with {project.show(list(reset))} before it opens "
                        "the port: what runs on the board stops (the first lines of its start may be missed).")
    actions.board.before_board(ctx, target, "Monitor with a reset" if reset else "Monitor", warnings, args.yes)
    name = target.board.name if target.board else target.port.device.rsplit("/", 1)[-1]
    if reset is not None:
        ctx.log.info("user action: reset of %s for the monitor", target.describe())
    if reset is not None and reset != "rts":
        step = [a.replace("{port}", target.port.device) for a in reset]
        if runner.run([step], ctx.cwd).status != "ok":
            raise FamiliarError(f"the reset of {target.describe()} failed: the monitor was not started")
    port = monitor.open_port(target.port.device, args.baud)
    if reset == "rts":
        monitor.reset_rts(port)
    save = actions.running.open_save(ctx, ("monitor", name), args.save, duration, True)
    ctx.ui.notice(f"monitor of {target.describe()} on {target.port.device}, {args.baud} baud; Ctrl+C ends it")
    ctx.log.info("monitor: %s", target.describe())
    try:
        status = monitor.run(port, ctx.ui.output, save, duration)
    finally:
        port.close()
        if save is not None:
            save.close()
    if status == "disconnected":
        ctx.ui.notice(f"monitor: {target.describe()} went away (disconnected)")
        ctx.log.info("monitor: %s: disconnected", target.describe())
        return EXIT_FAILED
    if status == "stopped":
        ctx.ui.notice(f"monitor: stopped after {args.duration} (--duration)")
        ctx.log.info("monitor: %s: stopped after %s (--duration)", target.describe(), args.duration)
        return EXIT_STOPPED
    ctx.log.info("monitor: %s: ended (Ctrl+C)", target.describe())
    return EXIT_INTERRUPTED


def _reset_of(ctx, target):
    """How to restart the board of a target: the reset of its board type."""
    types = boards.all_types(ctx.project)
    if target.board is not None and target.board.type in types:
        board_type = types[target.board.type]
    else:
        matching = boards.types_of(target.port, types)
        if len(matching) != 1:
            raise UsageError(f"--reset: no single board type for {target.describe()}, so familiar does not know "
                             "how to restart it; see: familiar board types")
        board_type = matching[0]
    if board_type.reset is None:
        raise UsageError(f"--reset: board type '{board_type.name}' has no reset, so familiar does not restart it "
                         '(reset = "rts" or a command in the type)')
    return board_type.reset


def _board_params():
    return (
        Param("--board", "the board, by its name in the collection", metavar="NAME"),
        Param("--role", "the board with this role in the profile", metavar="ROLE"),
        Param("--port", "the board on this port, e.g. /dev/ttyACM0", metavar="PORT"),
    )


COMMANDS = (
    Command("profile list", "list the profiles; * marks the one this run uses", profile_list),
    Command("profile create", "create a profile", profile_create, (
        Param("name", "the name: letters, digits, - and _"),
        Param("--project", "the project folder: in it and below, this profile is chosen by itself",
              metavar="DIR"),
        Param("--project-config", "the project's configuration file, if it is not familiar.toml in the project",
              metavar="FILE"),
    )),
    Command("profile show", "show a profile (default: the one this run uses)", profile_show, (
        Param("name", "the profile", optional=True, metavar="NAME"),
    )),
    Command("config check", "check every configuration file this run uses and show which ones they are",
            config_check),
    Command("config trust", "show the commands of the project configuration and trust it", config_trust, (
        Param("--yes", "trust without asking (for scripts)", type=bool),
    )),
    Command("doctor", "check that the environment is ready: programs, paths, ports, boards (changes nothing)",
            doctor_command),
    Command("run", "run a command of the project configuration", run, (
        Param("name", "the command; without it: the list of commands", optional=True, metavar="COMMAND"),
        Param("variant", "the variant, for a command that needs one", optional=True, metavar="VARIANT"),
        Param("--list", "list the commands, or the variants of COMMAND (with an output: built or not)", type=bool),
        Param("--built", "list only the variants of COMMAND that are built", type=bool),
        Param("--dry-run", "show what would run, run nothing", type=bool),
        Param("--save", "also save the output, each line with the time of the computer; without FILE: a new file "
              "in ~/.local/share/familiar/<profile>/", optional=True, metavar="FILE"),
        Param("--duration", "stop after this time: 30s, 15m, 2h, 2d", metavar="TIME"),
        *_board_params(),
        Param("--yes", "answer yes: trust a new or changed configuration, and what the command does to a board "
              "(for scripts)", type=bool),
    ), extra=True),
    Command("script list", "the scripts in the scripts folder, with what each does", script_list),
    Command("script run", "run one script of the scripts folder: familiar script run NAME -- ARGS", script_run, (
        Param("name", "the script: its file name, or without .py/.sh when that is clear", metavar="NAME"),
        Param("--dry-run", "show what would run, run nothing", type=bool),
        Param("--save", "also save the output, each line with the time of the computer; without FILE: a new file "
              "in ~/.local/share/familiar/<profile>/", optional=True, metavar="FILE"),
        Param("--duration", "stop after this time: 30s, 15m, 2h, 2d", metavar="TIME"),
    ), extra=True),
    Command("output list", "the outputs of the project's commands that exist: folder, size, time", output_list, (
        Param("command", "only the outputs of this command", optional=True, metavar="COMMAND"),
    )),
    Command("output remove", "remove outputs: some variants of a command, all of a command, or all", output_remove, (
        Param("command", "the command whose outputs go", optional=True, metavar="COMMAND"),
        Param("variants", "its variants to remove", many=True, metavar="VARIANT"),
        Param("--all", "all the outputs of COMMAND; without COMMAND: of every command", type=bool),
        Param("--dry-run", "show what would be removed, remove nothing", type=bool),
        Param("--yes", "remove without asking (for scripts)", type=bool),
    )),
    Command("board list", "the connected boards: their names, roles and types", board_list, (
        Param("--all", "also the boards of the collection that are not connected", type=bool),
    )),
    Command("board types", "the board types: how familiar recognises a board and reads its identifier",
            board_types),
    Command("board add", "add a board to your collection", board_add, (
        Param("name", "your name for it: letters, digits, - and _ (not its MAC: the name goes to the logs)"),
        Param("--port", "its port (default: the only unknown board that presents itself)", metavar="PORT"),
        Param("--type", "its board type (default: the one that fits its USB IDs)", metavar="TYPE"),
        Param("--id", "its identifier, for a board that does not present itself", metavar="ID"),
    )),
    Command("board rename", "give a board of the collection a new name (its roles follow it)", board_rename, (
        Param("old", "the board", metavar="NAME"),
        Param("new", "the new name", metavar="NEW"),
    )),
    Command("board remove", "remove a board from the collection, with its roles", board_remove, (
        Param("name", "the board", metavar="NAME"),
        Param("--yes", "remove without asking (for scripts)", type=bool),
    )),
    Command("board role", "set or clear the role of a board in this profile", board_role, (
        Param("name", "the board", metavar="NAME"),
        Param("role", "the role, e.g. nexus", optional=True, metavar="ROLE"),
        Param("--clear", "take its role away", type=bool),
    )),
    Command("board monitor", "show what a board writes to its serial port (read only)", board_monitor, (
        *_board_params(),
        Param("--baud", "the speed of the port (default: 115200)", type=int, default=115200),
        Param("--reset", "restarts the board (interrupts what runs on it), to see its start: after a yes, with "
              "the reset of its board type", type=bool),
        Param("--save", "also save the output, each line with the time of the computer; without FILE: a new file "
              "in ~/.local/share/familiar/<profile>/", optional=True, metavar="FILE"),
        Param("--duration", "stop after this time: 30s, 15m, 2h, 2d", metavar="TIME"),
        Param("--yes", "answer yes, e.g. to stop a familiar monitor that uses the port (for scripts)", type=bool),
    )),
    Command("board identify", "read the identifier of a board with the read_id of its type (interrupts the board)",
            board_identify, (
        Param("port", "its port, e.g. /dev/ttyUSB0", metavar="PORT"),
        Param("--type", "its board type (default: the one that fits its USB IDs)", metavar="TYPE"),
        Param("--yes", "do it without asking (for scripts)", type=bool),
    ), interrupts_board=True),
)
