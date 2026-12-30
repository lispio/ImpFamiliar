# SPDX-License-Identifier: Apache-2.0
"""The commands of the command line, described once (COMMANDS) for the parser.

Each handler reads its arguments, calls its action (familiar.actions, the core) and shows the result: text for a
person, or JSON with --json; and it chooses the exit code. Everything else is in the actions.
"""

import dataclasses

from .. import actions
from ..boards import catalog
from ..common import runner
from ..common.errors import EXIT_FAILED, EXIT_INTERRUPTED, EXIT_STOPPED, UsageError
from ..project import fill, pipeline
from .spec import Command, Param

GROUPS = {
    "profile": "manage the profiles (one set of configuration per project)",
    "config": "make, inspect and trust the configuration",
    "board": "the boards: connected ports, your collection, their types and roles",
    "role": "the roles a board may have: list them, add your own with what they mean",
    "output": "the folders the project's commands make (builds): list and remove them",
    "archive": "the builds kept after every run of a command with archive_flash or archive_info",
    "script": "the scripts of the project: list them, run one",
    "command": "the commands of the project: add one (familiar run lists and runs them)",
    "pipeline": "the pipelines of the project: commands, scripts and the monitor, one after another",
}


def profile_list(ctx, args):
    rows = actions.act_profile.list_all(ctx)
    lines = []
    for row in rows:
        line = f"{'*' if row['active'] else ' '} {row['name']}"
        if row["project"]:
            line += f"  (project: {row['project']})"
        lines.append(line)
    ctx.emit(rows, "\n".join(lines))


def profile_create(ctx, args):
    data = actions.act_profile.create(ctx, args.name, args.project, args.project_config)
    ctx.emit(data, f"profile '{data['name']}' created: {data['file']}")


def profile_show(ctx, args):
    row = actions.act_profile.show(ctx, args.name)
    text = [f"profile: {row['name']}{' (active)' if row['active'] else ''}", f"file:    {row['file']}",
            f"project: {row['project'] or '-'}", f"config:  {row['config'] or '-'}"]
    if row["paths"]:
        width = max(len(name) for name in row["paths"])
        text += ["paths:"] + [f"  {name:<{width}}  {folder}" for name, folder in row["paths"].items()]
    ctx.emit(row, "\n".join(text))


def profile_path(ctx, args):
    data = actions.act_profile.set_path(ctx, args.name, args.folder, args.clear)
    if data["path"] is None:
        ctx.emit(data, f"profile {data['profile']} has no path {data['name']}")
    else:
        ctx.emit(data, f"profile {data['profile']}: {data['name']} = {data['path']}")


def config_check(ctx, args):
    data = actions.act_config.check(ctx)
    ctx.emit(data, "\n".join(actions.act_config.check_lines(data)))


def config_path(ctx, args):
    data = actions.act_config.set_path(ctx, args.name, args.folder, args.clear)
    ctx.emit(data, "\n".join(actions.act_config.path_lines(data)))


def config_init(ctx, args):
    data = actions.act_config.init(ctx, args.folder)
    ctx.emit(data, "\n".join([f"created: {data['file']}"] + actions.act_config.init_lines(ctx, data)))


def doctor_command(ctx, args):
    found = actions.act_doctor.check(ctx)
    ctx.emit([dataclasses.asdict(f) for f in found], "\n".join(actions.act_doctor.lines(found)))
    return EXIT_FAILED if any(f.status == "problem" for f in found) else None


def config_trust(ctx, args):
    data, already = actions.act_config.trust(ctx, args.yes)
    ctx.emit(data, actions.act_config.trust_text(data, already))


def project_command(ctx, args):
    if args.notes:
        if args.device is not None:
            raise UsageError("give a DEVICE, or --notes")
        data = actions.act_project.notes(ctx)
        ctx.emit(data, "\n".join(actions.act_project.text_lines(data)))
    elif args.device is not None:
        data = actions.act_project.device(ctx, args.device)
        ctx.emit(data, "\n".join(actions.act_project.device_lines(data)))
    else:
        data = actions.act_project.show(ctx)
        ctx.emit(data, "\n".join(actions.act_project.lines(data)))


def library_command(ctx, args):
    if args.name is not None:
        data = actions.act_library.details(ctx, args.name)
        ctx.emit(data, "\n".join(actions.act_library.details_lines(data)))
    else:
        data = actions.act_library.show(ctx)
        ctx.emit(data, "\n".join(actions.act_library.lines(data)))


_EXIT_CODES = {"failed": EXIT_FAILED, "disconnected": EXIT_FAILED, "stopped": EXIT_STOPPED,
               "interrupted": EXIT_INTERRUPTED}


def _exit_code(status):
    """The exit code for how a run, a pipeline or a monitor ended: None when it ended well."""
    return _EXIT_CODES.get(status)


def _columns(rows, *parts, strip=True):
    """Lines of rows: the name, padded to the longest, then the other parts (each a function of the row)."""
    width = max((len(r["name"]) for r in rows), default=0)
    lines = ("  ".join([f"{r['name']:<{width}}"] + [part(r) for part in parts]) for r in rows)
    return "\n".join(line.rstrip() if strip else line for line in lines)


def _list(ctx, name, built_only=False):
    if name is None:
        rows = actions.act_run.commands(ctx)
        groups = actions.act_run.grouped(rows)
        if not groups or groups[0][0] is None:
            ctx.emit(rows, _columns(rows, lambda r: r["help"], strip=False) or "no commands")
            return
        width = max(len(r["name"]) for r in rows)
        lines = []
        for group, entries in groups:
            lines.append(f"{group}:")
            lines.extend(f"  {r['name']:<{width}}  {r['help']}".rstrip() for r in entries)
        ctx.emit(rows, "\n".join(lines))
        return
    command, kind, rows = actions.act_run.variants(ctx, name, built_only)

    def about(row):
        """Its help, and when its build is flashed with none of the tools of the command: with what it is."""
        unfit = "" if row["fits"] else f"({', '.join(row['programmer'])}: not with {', '.join(command.tools)})"
        return " ".join(part for part in (row["help"], unfit) if part)

    if kind == "none":
        ctx.emit(rows, f"command '{name}' takes no variant")
    elif kind == "built":
        states = {r["name"]: f"built {r['built']}  {actions.act_output.mib(r['size'])}" if r["built"] else "-"
                  for r in rows}
        state_width = max((len(s) for s in states.values()), default=0)
        text = _columns(rows, lambda r: f"{states[r['name']]:<{state_width}}", about)
        ctx.emit(rows, text or f"nothing built for '{command.name}'")
    elif kind == "ready":
        text = _columns(rows, lambda r: f"made {r['made']}", about)
        ctx.emit(rows, text or f"nothing ready for '{name}': it needs {command.needs}")
    else:
        ctx.emit(rows, _columns(rows, about, strip=False))


def run(ctx, args):
    actions.act_config.need_project(ctx)
    if args.built and args.name is None:
        raise UsageError("--built needs a command: familiar run COMMAND --built")
    if args.list or args.built or args.name is None:
        _list(ctx, args.name, args.built)
        return
    planned = actions.act_run.plan(ctx, args.name, args.variant, args.board, args.role, args.port, args.rest,
                                   args.extra, tag=args.tag, for_board=getattr(args, "for"))  # for: a word of Python
    if args.dry_run:
        data = actions.act_run.dry_run(ctx, planned)
        for warning in data["warnings"]:
            ctx.ui.notice(warning)
        board = f" (board: {data['board']})" if data["board"] else ""
        board += f" (for: {data['for']})" if data["for"] else ""
        ctx.emit(data, "\n".join([f"in {data['workdir']}{board}:"] + [f"  {fill.show(s)}" for s in data["steps"]]))
        return
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    return _exit_code(actions.act_run.run(ctx, planned, args.save, duration, args.duration, args.yes).status)


def command_create(ctx, args):
    data = actions.act_command.create(ctx, args.name, args.rest, args.about, args.group, args.interrupts, args.role,
                                      args.dry_run)
    for warning in data["warnings"]:
        ctx.ui.notice(f"warning: {warning}")
    ctx.emit(data, "\n".join(actions.act_command.create_lines(data)))


def _changed(ctx, data, kind, removed=False):
    """The result of an edit or a remove: in a dry run the warnings first, as the question shows them."""
    if not data["written"]:
        for warning in data["warnings"]:
            ctx.ui.notice(f"warning: {warning}")
    ctx.emit(data, "\n".join(actions.act_command.changed_lines(data, kind, removed)))


def command_edit(ctx, args):
    data = actions.act_command.edit(ctx, args.name, args.rest or None, args.about, args.group, args.interrupts,
                                    args.role, args.dry_run, args.yes)
    _changed(ctx, data, "command")


def command_remove(ctx, args):
    _changed(ctx, actions.act_command.remove(ctx, args.name, args.dry_run, args.yes), "command", removed=True)


# --- scripts ----------------------------------------------------------------------------------------------------

def script_list(ctx, args):
    rows, where = actions.act_script.list_all(ctx)
    every = actions.act_script.folders(ctx)
    for folder in every:
        if not folder.where.is_dir():
            ctx.ui.notice(f"warning: the scripts folder {folder.where} ({folder.path_name}) is not a folder")
    lines = actions.act_script.lines(rows)
    if len(every) > 1:  # under the name of each folder, as the commands under their groups
        shown = []
        for row, line in zip(rows, lines):
            if f"{row['folder']}:" not in shown:
                shown.append(f"{row['folder']}:")
            shown.append(f"  {line}")
        lines = shown
    ctx.emit(rows, "\n".join(lines) or f"no scripts in {where}")


def script_run(ctx, args):
    planned = actions.act_script.plan(ctx, args.name, args.rest)
    if args.dry_run:
        ctx.emit({"script": planned.path.name, "workdir": str(planned.cwd), "steps": [planned.step]},
                 f"in {planned.cwd}:\n  {fill.show(planned.step)}")
        return None
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    return _exit_code(actions.act_script.run(ctx, planned, args.save, duration, args.duration).status)


# --- pipelines --------------------------------------------------------------------------------------------------

def pipeline_list(ctx, args):
    rows = actions.act_pipeline.listing.list_all(ctx)

    def steps(row):
        last = row["last_run"]
        return f"({', '.join(row['steps'])})" + (
            f"; last run: {last['result']}, {actions.act_history.time_text(last['time'])}" if last else "")

    ctx.emit(rows, _columns(rows, lambda r: r["help"], steps) or "no pipelines")


def pipeline_create(ctx, args):
    steps = [pipeline.read_step(text) for text in args.step]
    data = actions.act_pipeline.listing.create(ctx, args.name, steps, args.about, args.dry_run, args.yes)
    ctx.emit(data, "\n".join(actions.act_pipeline.listing.create_lines(data)))


def pipeline_edit(ctx, args):
    steps = [pipeline.read_step(text) for text in args.step or ()]
    _changed(ctx, actions.act_pipeline.listing.edit(ctx, args.name, steps, args.about, args.dry_run, args.yes),
             "pipeline")


def pipeline_remove(ctx, args):
    _changed(ctx, actions.act_pipeline.listing.remove(ctx, args.name, args.dry_run, args.yes), "pipeline",
             removed=True)


def pipeline_history(ctx, args):
    runs = actions.act_pipeline_history.show(ctx, args.name, args.last, args.all)
    nothing = f"no history of pipeline '{args.name}' yet" if args.name else "no history yet"
    ctx.emit(runs, "\n".join(actions.act_pipeline_history.lines(runs, with_project=args.all)) or nothing)


def pipeline_run(ctx, args):
    planned = actions.act_pipeline.planning.plan(ctx, args.name)
    if not args.dry_run:
        if ctx.json:
            ctx.ui.keep_stdout()
        result = actions.act_pipeline.execution.run(ctx, planned, args.yes, args.tag, args.auto_archive)
        ctx.emit(result, "\n".join(actions.act_pipeline.execution.summary(result)))
        return _exit_code(result["status"])
    for warning in actions.act_pipeline.execution.check_tag(args.tag):
        ctx.ui.notice(warning)
    data = dict(actions.act_pipeline.planning.dry_run(ctx, planned), tag=args.tag or None,
                auto_archive=args.auto_archive)
    ctx.emit(data, "\n".join(actions.act_pipeline.planning.lines(data)))
    if data["problems"]:
        ctx.ui.notice(f"pipeline {data['pipeline']} would not start: {'; '.join(data['problems'])}")
        return EXIT_FAILED
    return None


# --- outputs ----------------------------------------------------------------------------------------------------

def _json_rows(rows):
    return [dict(r, path=str(r["path"])) for r in rows]


def output_list(ctx, args):
    proj = actions.act_config.need_project(ctx)
    rows = actions.act_output.list_all(ctx, args.command)
    ctx.emit(_json_rows(rows), "\n".join(actions.act_output.line(proj, r) for r in rows) or "no outputs")


def archive_info(ctx, args):
    data = actions.act_archive.info(ctx)
    ctx.emit(data, "\n".join(actions.act_archive.info_lines(data)))


def archive_list(ctx, args):
    if args.runs:
        rows = actions.act_archive.list_runs(ctx, args.archived, args.tag)
        ctx.emit(_json_rows(rows), "\n".join(actions.act_archive.list_runs_lines(rows, args.archived, args.tag)))
        return
    rows = actions.act_archive.list_all(ctx, args.archived, args.tag)
    ctx.emit(_json_rows(rows), "\n".join(actions.act_archive.list_lines(rows, args.archived, args.tag)))


def archive_add(ctx, args):
    rows = actions.act_archive.plan_add(ctx, args.idents, args.tag)
    if not rows:
        ctx.emit([], "nothing to copy")
        return
    total = actions.act_output.mib(sum(r["size"] for r in rows))
    lines = actions.act_archive.build_lines(rows)
    count = actions.act_archive.count_text(rows)
    if args.dry_run:
        for warning in actions.act_archive.add_warnings(rows, actions.act_archive.free(ctx)):
            ctx.ui.notice(warning)
        ctx.emit(_json_rows(rows), "\n".join(lines + [f"would copy {count} to the archive, {total}"]))
        return
    actions.act_archive.add(ctx, rows, args.yes)
    ctx.emit(_json_rows(rows), "\n".join(lines + [f"copied {count} to the archive, {total}"]))


def archive_remove(ctx, args):
    rows = actions.act_archive.plan_remove(ctx, args.idents, args.archived)
    total = actions.act_output.mib(sum(r["size"] for r in rows))
    where = actions.act_archive.part_text(args.archived)
    count = actions.act_archive.count_text(rows)
    if args.dry_run:
        for warning in actions.act_archive.remove_warnings(rows, args.archived):
            ctx.ui.notice(warning)
        lines = actions.act_archive.build_lines(rows)
        ctx.emit(_json_rows(rows), "\n".join(lines + [f"would remove {count} from {where}, {total}"]))
        return
    actions.act_archive.remove(ctx, rows, args.archived, args.yes)
    ctx.emit(_json_rows(rows), f"removed {count} from {where}, {total}")


def archive_tag(ctx, args):
    rows, warnings = actions.act_archive.plan_tag(ctx, args.ident, args.tag)
    for warning in warnings:
        ctx.ui.notice(warning)
    if not rows:
        ctx.emit([], "nothing to change")
        return
    if args.dry_run:
        rule = actions.act_archive.kept_by_rule(ctx, rows, args.tag)
        if rule:
            ctx.ui.notice(f"{rows[0]['id']} would be kept in the archive for good (tag {args.tag} matches "
                          f"[archive] keep {rule[0]})")
    else:
        actions.act_archive.tag(ctx, rows, args.tag)
    ctx.emit([dict(r, tag=args.tag or None, path=str(r["path"])) for r in rows],
             actions.act_archive.tag_text(rows, args.tag, not args.dry_run))


def archive_flash(ctx, args):
    kept = actions.act_archive.choose(ctx, args.ident, args.name, args.variant, args.tag)
    planned = actions.act_run.plan(ctx, args.name, None, args.board, args.role, args.port, None, args.extra,
                                   build=kept)
    if args.dry_run:
        data = actions.act_run.dry_run(ctx, planned)
        for warning in data["warnings"]:
            ctx.ui.notice(warning)
        board = f" (board: {data['board']})" if data["board"] else ""
        ctx.emit(data, "\n".join([f"build {data['build']}: {data['file']}", f"in {data['workdir']}{board}:"]
                                 + [f"  {fill.show(s)}" for s in data["steps"]]))
        return None
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    return _exit_code(actions.act_run.run(ctx, planned, args.save, duration, args.duration, args.yes).status)


def output_remove(ctx, args):
    proj = actions.act_config.need_project(ctx)
    rows = actions.act_output.plan_remove(ctx, args.command, args.variants, args.all)
    if not rows:
        ctx.emit([], "nothing to remove")
        return
    total = actions.act_output.mib(sum(r["size"] for r in rows))
    if args.dry_run:
        listing = "\n".join(actions.act_output.line(proj, r) for r in rows)
        ctx.emit(_json_rows(rows), f"{listing}\nwould remove {len(rows)} folder(s), {total}")
        return
    actions.act_output.remove(ctx, rows, args.yes)
    ctx.emit(_json_rows(rows), f"removed {len(rows)} folder(s), {total}")


# --- boards -----------------------------------------------------------------------------------------------------

def _note(row):
    return f"; note: {row['note']}" if row["note"] else ""


def _role(row):
    """", role node +nexus, tools west, jlink": the role, then the extra roles, each with a +; the tools of the
    board, when it has them."""
    tools = f", tools {', '.join(row['tools'])}" if row.get("tools") else ""
    if not row["role"]:
        return tools
    return f", role {row['role']}" + "".join(f" +{r}" for r in row["extra_roles"]) + tools


def _last_run(row):
    """"; last run: flash blinky, 2026-12-11 14:02", with the result when it was not ok."""
    run = row["last_run"]
    if not run:
        return ""
    return f"; last run: {actions.act_history.run_text(run)}, {actions.act_history.time_text(run['time'])}"


def _used(row):
    return f", in use by {', '.join(row['in_use'])}" if row["in_use"] else ""


def _board_lines(row):
    """The line of a connected board; one with several ports, or with linked devices, has a line for each port."""
    several = row["ports"] if len(row["ports"]) > 1 or row["links"] else []

    def about(port):
        words = [word for word in (port["name"], "monitor" if port["monitor"] else None) if word]
        return f" ({', '.join(words)})" if words else ""

    return [_port_text(row) + ("" if several else _used(row)) + _last_run(row) + _note(row)] + [
        f"    port {p['interface']}: {p['port']}{about(p)}{_used(p)}" for p in several]


def _port_text(row):
    counts = [f"{len(row['ports'])} ports"] if len(row["ports"]) > 1 else []
    devices = [row["main_connected"], *(link["connected"] for link in row["links"])]
    if not all(devices):
        counts.append(f"{devices.count(True)} of {len(devices)} devices")
    count = f" ({', '.join(counts)})" if counts else ""
    where = f"{row['port']}{count}:"
    if row["board"]:
        return f"{where} {row['board']} ({row['type']}{_role(row)}{'' if row['ports'] else ', no serial port'})"
    maker = f" ({row['manufacturer']})" if row["manufacturer"] else ""
    types = f", type {' or '.join(row['types'])}" if row["types"] else ", no board type for it"
    if row["id"] is not None:
        return (f"{where} unknown board{maker}{types}, id {row['id']}; "
                f"add it: familiar board add NAME --port {row['port']}")
    if row["candidates"]:
        return f"{where} one of {', '.join(row['candidates'])}{types} (it does not present itself)"
    return f"{where} unknown board{maker}{types} (it does not present itself); see: familiar board types"


def board_list(ctx, args):
    rows = actions.act_board.list_all(ctx, args.all)
    lines = [line for r in rows if r["port"] for line in _board_lines(r)] or ["no USB serial port connected"]
    for row in rows:
        if row["port"] is None:
            lines.append(f"not connected: {row['board']} ({row['type']}{_role(row)}){_last_run(row)}{_note(row)}")
    ctx.emit(rows, "\n".join(lines))


def board_types(ctx, args):
    rows = actions.act_board.type_rows(ctx)
    lines = []
    for r in rows:
        lines.append(f"{r['name']}  {r['vid']}:{r['pid']}  id: {r['id']}  ({r['source']})  {r['help']}".rstrip())
        if r["id_hint"]:
            lines.append(f"    read the id: {r['id_hint']}")
        if r["monitor_port"]:
            lines.append(f"    the monitor opens port {r['monitor_port']}")
    if not rows:
        lines.append(f"no board types: write them in {catalog.types_path()} (or [[types]] in the project)")
    ctx.emit(rows, "\n".join(lines))


def board_add(ctx, args):
    data = actions.act_board.add(ctx, args.name, args.port, args.type, args.id, args.tools or ())
    ctx.emit(data, f"board '{data['name']}' added ({data['type']}); its role in this project: familiar board role "
                   f"{data['name']} ROLE")


def board_rename(ctx, args):
    data = actions.act_board.rename(ctx, args.old, args.new)
    ctx.emit(data, f"board '{data['old']}' is now '{data['new']}' (its roles in every profile too)")


def board_remove(ctx, args):
    data = actions.act_board.remove(ctx, args.name, args.yes)
    ctx.emit(data, f"board '{data['name']}' removed")


def board_role(ctx, args):
    given = [args.role is not None, args.clear, args.add_extra is not None, args.remove_extra is not None]
    if given.count(True) != 1:
        raise UsageError("give one of: ROLE, --clear, --add-extra ROLE, --remove-extra ROLE")
    if args.add_extra is not None:
        data = actions.act_board.add_extra(ctx, args.name, args.add_extra)
    elif args.remove_extra is not None:
        data = actions.act_board.remove_extra(ctx, args.name, args.remove_extra)
    else:
        data = actions.act_board.set_role(ctx, args.name, args.role, args.clear)
    if data["role"] is None:
        ctx.emit(data, f"board '{data['name']}' has no role in profile {ctx.profile}")
    else:
        extra = f", extra roles: {', '.join(data['extra_roles'])}" if data["extra_roles"] else ""
        ctx.emit(data, f"board '{data['name']}' is {data['role']} in profile {ctx.profile}{extra}")


def role_list(ctx, args):
    rows = actions.act_role.roles(ctx)
    file = ctx.project.path.name if ctx.project else None
    ctx.emit(rows, "\n".join(actions.act_role.roles_lines(rows, file, ctx.profile)))


def role_add(ctx, args):
    data = actions.act_role.add_role(ctx, args.name, args.meaning)
    ctx.emit(data, f"role '{data['name']}' added in profile {ctx.profile}; give it to a board: familiar board role "
                   f"BOARD {data['name']}")


def role_help(ctx, args):
    data = actions.act_role.set_role_help(ctx, args.name, args.meaning)
    ctx.emit(data, f"role '{data['name']}': " + (data["help"] or "(what it means is not said)"))


def role_remove(ctx, args):
    data = actions.act_role.remove_role(ctx, args.name)
    ctx.emit(data, f"role '{data['name']}' removed from profile {ctx.profile}")


def board_note(ctx, args):
    data = actions.act_board.set_note(ctx, args.name, args.note, args.clear)
    ctx.emit(data, f"board '{data['name']}' {'has a new note' if data['note'] else 'has no note'}")


def board_tools(ctx, args):
    data = actions.act_board.set_tools(ctx, args.name, args.tools or (), args.clear)
    tools = f"tools {', '.join(data['tools'])}" if data["tools"] else "no tools: any command fits it"
    ctx.emit(data, f"board '{data['name']}': {tools}")


def board_port(ctx, args):
    data = actions.act_board.set_port(ctx, args.board, args.number, args.monitor, args.name, args.clear)
    about = [f"called {data['port_name']}" if data["port_name"] else "without a name",
             "the monitor opens it" if data["monitor"] else "not the one of the monitor"]
    ctx.emit(data, f"port {data['port']} of board '{data['name']}': {', '.join(about)}")


def board_link(ctx, args):
    data = actions.act_board.link(ctx, args.board, args.port, args.name)
    monitor = (f"the monitor opens port {data['monitor']}" if data["monitor"] else
               f"the port for the monitor: familiar board port {data['name']} PORT --monitor")
    ctx.emit(data, f"'{data['link']}' is linked with board '{data['name']}' (port {', '.join(data['ports'])}); "
                   f"{monitor}")


def board_unlink(ctx, args):
    data = actions.act_board.unlink(ctx, args.board, args.name)
    ctx.emit(data, f"'{data['link']}' is no longer linked with board '{data['name']}'")


def board_history(ctx, args):
    events = actions.act_history.show(ctx, args.name, args.last, args.this_project)
    ctx.emit(events, "\n".join(actions.act_history.lines(events, with_board=args.name is None))
             or ((f"no history of board '{args.name}'" if args.name else "no history")
                 + (" in this project yet" if args.this_project else " yet")))


def board_identify(ctx, args):
    result, port, board_type = actions.act_board.identify(ctx, args.port, args.type, args.yes)
    if result.status != "ok":
        return _exit_code(result.status) or EXIT_FAILED
    ctx.ui.notice(f"add it: familiar board add NAME --port {port.device} --type {board_type.name} --id ID")


def board_monitor(ctx, args):
    duration = runner.parse_duration(args.duration) if args.duration is not None else None
    status = actions.act_monitor.watch(ctx, args.board, args.role, args.port, args.baud, args.reset, args.save,
                                       duration, args.duration, args.yes, args.extra, reconnect=args.reconnect)
    return _exit_code(status)


def tui_command(ctx, args):
    try:
        import textual  # noqa: F401  (only to know whether it is installed)
    except ImportError:
        hint = f', or set mode = "cli" in {ctx.user_path}' if getattr(args, "from_mode", False) else ""
        raise UsageError(f'the TUI needs Textual, which is not installed: pip install "imp-familiar[tui]"{hint}'
                         ) from None
    from ..tui import start
    return start.main(ctx)


TUI = Command("tui", "open the TUI (also: a bare familiar with mode = \"tui\" in the user configuration)",
              tui_command)


_BOARD_PARAMS = (  # which board it works on
    Param("--board", "the board, by its name in the collection", metavar="NAME"),
    Param("--role", "the board with this role in the profile", metavar="ROLE"),
    Param("--extra", "with --role: also a board that has the role as an extra role", type=bool),
    Param("--port", "the board on this port, e.g. /dev/ttyACM0; or a port of the board: its number (04) or your name "
          "for it", metavar="PORT"),
)
_OUTPUT_PARAMS = (  # of everything that shows the output of a program or of a board
    Param("--save", "also save the output, each line with the time of the computer; without FILE: a new file "
          "in <profile>/ of [save] folder, or of ~/.local/share/familiar", optional=True, metavar="FILE"),
    Param("--duration", "stop after this time: 30s, 15m, 2h, 2d", metavar="TIME"),
)


COMMANDS = (
    TUI,
    Command("cli", "the help of the command line, also with mode = \"tui\" (a command given runs in it always)",
            lambda ctx, args: None),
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
    Command("profile path", "set or clear a folder of [paths] in this profile, e.g. scripts (over the project's)",
            profile_path, (
                Param("name", "the path, e.g. scripts: lowercase letters, digits and _", metavar="NAME"),
                Param("folder", "the folder; it must be there", optional=True, metavar="FOLDER"),
                Param("--clear", "take the path away", type=bool),
            )),
    Command("config check", "check every configuration file this run uses and show which ones they are",
            config_check),
    Command("config path", "set or clear the folder of the saved outputs, of the histories or of the archive (for "
            "every profile)", config_path, (
                Param("name", "save: the outputs of --save without FILE; history: of the boards and the pipelines; "
                      "archive: the builds kept", choices=("save", "history", "archive")),
                Param("folder", "the folder; it must be there", optional=True, metavar="FOLDER"),
                Param("--clear", "the default folder again", type=bool),
            )),
    Command("config init", "make a new familiar.toml: one command that works, and examples (never over a file)",
            config_init, (
                Param("folder", "the folder of the project (default: the current one)", optional=True,
                      metavar="FOLDER"),
            )),
    Command("config trust", "show the commands and pipelines of the project and trust their files", config_trust, (
        Param("--yes", "trust without asking (for scripts)", type=bool),
    )),
    Command("doctor", "check that the environment is ready: programs, paths, ports, boards (changes nothing)",
            doctor_command),
    Command("project", "the card of the project: what it is, its devices, parts, documents and notes",
            project_command, (
                Param("device", "one device: its board, parts and wiring", optional=True, metavar="DEVICE"),
                Param("--notes", "the notes of the project", type=bool),
            )),
    Command("library", "your boards and the modules of your projects: where each of them is used",
            library_command, (
                Param("name", "one board or module: its roles, or its devices and their documents", optional=True,
                      metavar="NAME"),
            )),
    Command("run", "run a command of the project configuration", run, (
        Param("name", "the command; without it: the list of commands", optional=True, metavar="COMMAND"),
        Param("variant", "the variant, for a command that needs one", optional=True, metavar="VARIANT"),
        Param("--list", "list the commands, or the variants of COMMAND (with an output: built or not)", type=bool),
        Param("--built", "list only the variants of COMMAND that are built", type=bool),
        Param("--dry-run", "show what would run, run nothing", type=bool),
        Param("--tag", "the tag of the build it keeps (a command with archive_flash or archive_info), e.g. v0.1.0; "
              "without it the build has none", metavar="TAG"),
        Param("--for", "the board of the collection the build it keeps is for (a command with archive_flash or "
              "archive_info that works on no board): in the history of the board, and in the panel Builds of the "
              "TUI", metavar="BOARD"),
        *_OUTPUT_PARAMS,
        *_BOARD_PARAMS,
        Param("--yes", "answer yes: trust a new or changed configuration, and what the command does to a board "
              "(for scripts)", type=bool),
    ), extra=True),
    Command("command create", "add a command to the project configuration, written after -- as in the terminal: "
            "familiar command create NAME -- west build ...; what is in the file stays as it is", command_create, (
                Param("name", "its name: letters, digits, - and _", metavar="NAME"),
                Param("--group", "the section it is shown in, e.g. build", metavar="GROUP"),
                Param("--about", "what it does, in quotes", default="", metavar="HELP"),
                Param("--interrupts", "for a command that stops what runs on the board (a flash): what happens to it, "
                                      "in quotes; shown, and asked before each run", metavar="TEXT"),
                Param("--role", "the role of the board it is for: on a board with another role it is a warning "
                                "before it runs", metavar="ROLE"),
                Param("--dry-run", "check it and show what would be written, write nothing", type=bool),
            ), extra=True),
    Command("command edit", "change a command of the project configuration: what is given takes the place of what is "
            "written, the rest stays in its lines; the change is shown and asked first", command_edit, (
                Param("name", "the command", metavar="NAME"),
                Param("--group", "the section it is shown in; \"\": none", metavar="GROUP"),
                Param("--about", "what it does, in quotes; \"\": nothing", metavar="HELP"),
                Param("--interrupts", "what happens to the board, in quotes; \"\": it is not asked before",
                      metavar="TEXT"),
                Param("--role", "the role of the board it is for; \"\": none", metavar="ROLE"),
                Param("--dry-run", "check it and show what would change, write nothing", type=bool),
                Param("--yes", "answer yes: write it without the question (for scripts)", type=bool),
            ), extra=True),
    Command("command remove", "take a command out of the project configuration, after a question; its history stays",
            command_remove, (
                Param("name", "the command", metavar="NAME"),
                Param("--dry-run", "show what would be taken out, write nothing", type=bool),
                Param("--yes", "answer yes: take it out without the question (for scripts)", type=bool),
            )),
    Command("script list", "the scripts of the scripts folders, with what each does", script_list),
    Command("script run", "run one script of the scripts folders: familiar script run NAME -- ARGS", script_run, (
        Param("name", "the script: its file name, or without .py/.sh when that is clear; FOLDER/NAME when "
              "two folders have it", metavar="NAME"),
        Param("--dry-run", "show what would run, run nothing", type=bool),
        *_OUTPUT_PARAMS,
    ), extra=True),
    Command("pipeline list", "the pipelines of the project: the steps of each, and how it ended last", pipeline_list),
    Command("pipeline create", "add a pipeline to the file of the pipelines; what is there stays as it is",
            pipeline_create, (
                Param("name", "its name: letters, digits, - and _", metavar="NAME"),
                Param("--step", "a step, written as in the file, in quotes: '{ run = \"build\", variant = \"small\" }' "
                                "(repeat it for each step, in their order)", many=True, required=True, metavar="STEP"),
                Param("--about", "what it does, in quotes", default="", metavar="HELP"),
                Param("--dry-run", "check it and show what would be written, write nothing", type=bool),
                Param("--yes", "answer yes: make the file of the pipelines, when the project has none (for scripts)",
                      type=bool),
            )),
    Command("pipeline edit", "change a pipeline: --step takes the place of all its steps, --about of what it does; the "
            "rest stays in its lines; the change is shown and asked first", pipeline_edit, (
                Param("name", "the pipeline", metavar="NAME"),
                Param("--step", "a step, written as in the file, in quotes (repeat it for each step, in their order)",
                      many=True, metavar="STEP"),
                Param("--about", "what it does, in quotes; \"\": nothing", metavar="HELP"),
                Param("--dry-run", "check it and show what would change, write nothing", type=bool),
                Param("--yes", "answer yes: write it without the question (for scripts)", type=bool),
            )),
    Command("pipeline remove", "take a pipeline out of the file of the pipelines, after a question; its history and "
            "its runs in the archive stay", pipeline_remove, (
                Param("name", "the pipeline", metavar="NAME"),
                Param("--dry-run", "show what would be taken out, write nothing", type=bool),
                Param("--yes", "answer yes: take it out without the question (for scripts)", type=bool),
            )),
    Command("pipeline run", "run a pipeline: its steps one after another, to the first that fails", pipeline_run, (
        Param("name", "the pipeline", metavar="NAME"),
        Param("--dry-run", "show what would run and on which boards, run nothing", type=bool),
        Param("--tag", "the tag of the run and of every build it keeps, e.g. v0.1.0; without it: none",
              metavar="TAG"),
        Param("--auto-archive", "copy the run, with its builds and logs, to the archive at its end, whatever the "
              "result; without it: only in current (familiar archive add run.ID copies it later)", type=bool),
        Param("--yes", "answer yes: trust new or changed files, and what the steps do to the boards (for scripts)",
              type=bool),
    )),
    Command("pipeline history", "when the pipelines of this project ran and how they ended; the newest first",
            pipeline_history, (
                Param("name", "the pipeline (default: every one)", optional=True, metavar="NAME"),
                Param("--last", f"how many (default: {actions.act_history.LAST})", type=int,
                      default=actions.act_history.LAST, metavar="N"),
                Param("--all", "of every project, not only of this one", type=bool),
            )),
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
    Command("archive info", "what is kept in the archive and where: the folders and their size, the commands and "
            "their files, the commands that flash from it, the builds and the runs of pipelines in current and in the "
            "archive", archive_info),
    Command("archive list", "the builds in current, or in the archive, those of runs of pipelines too: by role and "
            "variant, the newest first; ID, command, result, tag, size, whether the other has a copy, and the run "
            "of a build of a run; with --runs the runs of pipelines", archive_list, (
                Param("--archived", "the builds in the archive, not in current", type=bool),
                Param("--tag", "only the builds of this tag", metavar="TAG"),
                Param("--runs", "the runs of pipelines, by pipeline: ID, result, steps, builds, tag, size", type=bool),
            )),
    Command("archive add", "copy builds or runs of pipelines (with their builds) of current to the archive, where "
            "they stay for good; each copy is checked, and current keeps its own", archive_add, (
                Param("idents", "the IDs of the builds or runs (familiar archive list, --runs)", many=True,
                      metavar="ID"),
                Param("--tag", "every build and run of current of this tag, in place of the IDs", metavar="TAG"),
                Param("--dry-run", "show what would be copied, copy nothing", type=bool),
                Param("--yes", "answer yes to the warning of copies in current that are not the files kept",
                      type=bool),
            )),
    Command("archive remove", "remove builds or runs of pipelines (with their builds) from current, or with "
            "--archived from the archive; a copy in the other stays, and one that is the last copy is a warning",
            archive_remove, (
                Param("idents", "the IDs of the builds or runs (familiar archive list, --runs)", many=True,
                      metavar="ID"),
                Param("--archived", "remove them from the archive, not from current", type=bool),
                Param("--dry-run", "show what would be removed, remove nothing", type=bool),
                Param("--yes", "remove without asking (for scripts); the warnings are shown all the same",
                      type=bool),
            )),
    Command("archive tag", "give a build kept in current or in the archive a tag, e.g. v0.1.0, or take its tag "
            "away; every copy of it gets the tag, and its ID stays", archive_tag, (
                Param("ident", "the ID of the build (familiar archive list)", metavar="ID"),
                Param("tag", "the tag; \"\": no tag", metavar="TAG"),
                Param("--dry-run", "show what would change, change nothing", type=bool),
            )),
    Command("archive flash", "flash a build kept in current or in the archive with a command that has needs and "
            "{file}: its copy of the file of needs is the {file}", archive_flash, (
                Param("ident", "the ID of a build in current or in the archive (familiar archive list), or latest: "
                      "the newest in current that fits (with --tag: of that tag, in current or the archive)",
                      metavar="ID"),
                Param("name", "the command that flashes it", metavar="COMMAND"),
                Param("variant", "only a build of this variant (needed when several fit)", optional=True,
                      metavar="VARIANT"),
                Param("--dry-run", "show what would run and the build, run nothing", type=bool),
                Param("--tag", "with latest: the newest build of this tag, in current or in the archive",
                      metavar="TAG"),
                *_OUTPUT_PARAMS,
                *_BOARD_PARAMS,
                Param("--yes", "answer yes: trust a new or changed configuration, what the command does to a board, "
                      "and the warnings of the build (it failed, its copy was changed)", type=bool),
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
        Param("--tools", "a tool it is flashed and debugged with, e.g. jlink (repeat it for each)", many=True,
              metavar="TOOL"),
    )),
    Command("board rename", "give a board of the collection a new name (its roles follow it)", board_rename, (
        Param("old", "the board", metavar="NAME"),
        Param("new", "the new name", metavar="NEW"),
    )),
    Command("board remove", "remove a board from the collection, with its roles", board_remove, (
        Param("name", "the board", metavar="NAME"),
        Param("--yes", "remove without asking (for scripts)", type=bool),
    )),
    Command("board role", "set or clear the role of a board in this profile, or its extra roles", board_role, (
        Param("name", "the board", metavar="NAME"),
        Param("role", "the role, e.g. nexus", optional=True, metavar="ROLE"),
        Param("--clear", "take its role away (its extra roles go first)", type=bool),
        Param("--add-extra", "give it an extra role (it needs a role)", metavar="ROLE"),
        Param("--remove-extra", "take an extra role away", metavar="ROLE"),
    )),
    Command("role list", "the roles: of the project and of this profile, what they mean, the boards with each",
            role_list),
    Command("role add", "add a role in this profile, with what it means", role_add, (
        Param("name", "the role: letters, digits, - and _", metavar="NAME"),
        Param("meaning", "what it means, in quotes, e.g. \"the hub\" (one line, at most 200 characters)",
              optional=True, default="", metavar="HELP"),
    )),
    Command("role help", "change what a role of this profile means (without HELP: not said)", role_help, (
        Param("name", "the role", metavar="NAME"),
        Param("meaning", "what it means, in quotes", optional=True, default="", metavar="HELP"),
    )),
    Command("role remove", "remove a role of this profile (not while a board has it)", role_remove, (
        Param("name", "the role", metavar="NAME"),
    )),
    Command("board note", "write or clear your short note on a board of the collection (one line)", board_note, (
        Param("name", "the board", metavar="NAME"),
        Param("note", "the note, in quotes, e.g. \"loose USB socket\" (at most 200 characters)", optional=True,
              metavar="NOTE"),
        Param("--clear", "take the note away", type=bool),
    )),
    Command("board tools", "the tools a board of the collection is flashed and debugged with (commands with tools "
            "fit it only when it has them all)", board_tools, (
        Param("name", "the board", metavar="NAME"),
        Param("tools", "the tools, e.g. west jlink (they replace those it has)", many=True, metavar="TOOL"),
        Param("--clear", "take its tools away: any command fits it", type=bool),
    )),
    Command("board port", "a port of a board with several: the one the monitor opens, your name for it", board_port, (
        Param("board", "the board", metavar="BOARD"),
        Param("number", "the number of the port, e.g. 04 or usb/00 (familiar board list shows it)", metavar="PORT"),
        Param("--monitor", "the monitor opens this port", type=bool),
        Param("--name", "your name for it: letters, digits, - and _, e.g. logs", metavar="NAME"),
        Param("--clear", "take its name away, and the choice for the monitor", type=bool),
    )),
    Command("board link", "link another USB device with a board: its second cable, or a USB-UART adapter", board_link, (
        Param("board", "the board", metavar="BOARD"),
        Param("port", "the port of the device now, e.g. /dev/ttyUSB0", metavar="PORT"),
        Param("--name", "your name for it: letters, digits, - and _, e.g. usb or uart; the same name again: the same "
              "device, when it presents itself in another way", required=True, metavar="NAME"),
    )),
    Command("board unlink", "take a linked USB device away from a board", board_unlink, (
        Param("board", "the board", metavar="BOARD"),
        Param("name", "the name of the link (familiar board list shows it)", metavar="NAME"),
    )),
    Command("board history", "what was done with a board, or with all of them, in every profile; the newest first",
            board_history, (
                Param("name", "the board (default: every board)", optional=True, metavar="NAME"),
                Param("--last", f"how many (default: {actions.act_history.LAST})", type=int,
                      default=actions.act_history.LAST, metavar="N"),
                Param("--this-project", "only what was done in the project of this run", type=bool),
            )),
    Command("board monitor", "show what a board writes to its serial port (read only)", board_monitor, (
        *_BOARD_PARAMS,
        Param("--baud", "the speed of the port (default: 115200)", type=int, default=115200),
        Param("--reset", "restarts the board (interrupts what runs on it), to see its start: after a yes, with "
              "the reset of its board type", type=bool),
        Param("--reconnect", "when the board goes away, wait for it and go on; with TIME (10s, 5m) at most that long "
              "each time, then it is an error; without TIME: [monitor] reconnect, or no limit", optional=True,
              metavar="TIME"),
        *_OUTPUT_PARAMS,
        Param("--yes", "answer yes, e.g. to stop a familiar monitor that uses the port (for scripts)", type=bool),
    )),
    Command("board identify", "read the identifier of a board with the read_id of its type (interrupts the board)",
            board_identify, (
        Param("port", "its port, e.g. /dev/ttyUSB0", metavar="PORT"),
        Param("--type", "its board type (default: the one that fits its USB IDs)", metavar="TYPE"),
        Param("--yes", "do it without asking (for scripts)", type=bool),
    )),
)
