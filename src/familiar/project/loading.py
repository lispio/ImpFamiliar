# SPDX-License-Identifier: Apache-2.0
"""Reading a project configuration: every variant, command, path, board type and role checked, then the Project, with
its card and its pipelines."""

import os
from dataclasses import replace
from pathlib import Path

from ..archive import tags
from ..boards import catalog
from ..common.template import expand, placeholders
from ..config import reading
from ..config.schema import NAME
from ..config.validate import fail, known, named, tool_names
from . import card, pipeline
from .fill import output_path, templates, variants_of
from .model import BOARD_VALUES, BUILDS, BUILTINS, FILE, KEY, RESERVED, CommandDef, Project, Variant

_COMMAND_KEYS = ("name", "help", "variant", "run", "steps", "shell", "low_priority", "endless", "output", "needs",
                 "board", "interrupts", "args", "default_args", "group", "archive_flash", "archive_info", "role",
                 "tools")
PROGRAMMER = "programmer"  # of a variant: for familiar, not a value of the steps
_PROJECT_KEYS = ("workdir", "name", "help", "notes", "pipelines")  # all of them strings


def _variants(path, data):
    sets = {}
    if not isinstance(data, dict):
        fail(path, "variants", "must be a table of sets, e.g. [[variants.app]]")
    for set_name, entries in data.items():
        if not NAME.fullmatch(set_name):
            fail(path, f"variants.{set_name}", "a set name may have only letters, digits, - and _")
        table = f"variants.{set_name}"
        if not entries:
            fail(path, table, f"must be a list of entries: [[{table}]]")
        variants = {}
        for name, where, entry in named(path, table, entries, table):
            entry = dict(entry)
            programmer = tool_names(path, where, PROGRAMMER, entry.pop(PROGRAMMER, []), one=True)
            for key, value in entry.items():
                if not KEY.fullmatch(key):
                    fail(path, where, f"invalid key '{key}': use lowercase letters, digits and _")
                if not isinstance(value, str):
                    fail(path, where, f"{key} must be a string")
            variants[name] = Variant(name, entry.get("help", ""), entry, programmer)
        sets[set_name] = variants
    return sets


def _steps(path, where, entry, shell):
    has_run, has_steps = "run" in entry, "steps" in entry
    if has_run == has_steps:
        fail(path, where, "give either run or steps")
    steps = [entry["run"]] if has_run else entry["steps"]
    if shell:
        if not isinstance(steps, list) or not steps or not all(isinstance(s, str) and s.strip() for s in steps):
            fail(path, where, "with shell = true, run is a string and steps a list of strings")
        return tuple(steps)
    ok = isinstance(steps, list) and steps and all(
        isinstance(s, list) and s and all(isinstance(a, str) for a in s) for s in steps)
    if not ok:
        fail(path, where, 'run is a list of arguments (["west", "build"]), steps a list of such lists')
    return tuple(tuple(s) for s in steps)


def read_commands(path, data, sets, names):
    """The CommandDefs of [[commands]] (data), checked; sets: the variants; names: the values a command may use
    besides the variant: the built-in ones and the paths."""
    commands = {}
    for name, where, entry in named(path, "commands", data, "command"):
        known(path, where, entry, _COMMAND_KEYS)
        for key in ("help", "variant", "output", "needs", "interrupts", "group", "role"):
            if key in entry and not isinstance(entry[key], str):
                fail(path, where, f"{key} must be a string")
        if "group" in entry and not NAME.fullmatch(entry["group"]):
            fail(path, where, "group must be a name: letters, digits, - and _ (e.g. build, board, checks)")
        if "role" in entry and not NAME.fullmatch(entry["role"]):
            fail(path, where, "role must be the name of a role: letters, digits, - and _")
        for key in ("shell", "low_priority", "endless", "board", "args"):
            if key in entry and not isinstance(entry[key], bool):
                fail(path, where, f"{key} must be true or false")
        variant = entry.get("variant")
        if variant is not None and variant not in sets:
            fail(path, where, f"no set of variants '{variant}' (see [[variants.{variant}]])")
        for key in ("interrupts", "tools"):
            if key in entry and not entry.get("board"):
                fail(path, where, f"{key} is for a command with board = true")
        tools = tool_names(path, where, "tools", entry.get("tools", []))
        default_args = entry.get("default_args", [])
        if "default_args" in entry and not entry.get("args"):
            fail(path, where, "default_args is for a command with args = true")
        if not isinstance(default_args, list) or not all(isinstance(a, str) for a in default_args):
            fail(path, where, "default_args is a list of arguments, e.g. [\"{logs}\"]")
        for key in ("archive_flash", "archive_info"):
            files = entry.get(key, [])
            if not isinstance(files, list) or not all(isinstance(f, str) and f for f in files):
                fail(path, where, f"{key} is a list of files, e.g. [\"{{builds}}/{{app.name}}/zephyr/zephyr.hex\"]")
        shell = entry.get("shell", False)
        command = CommandDef(name, entry.get("help", ""), variant, _steps(path, where, entry, shell), shell,
                             entry.get("low_priority", False), entry.get("endless", False), entry.get("output"),
                             entry.get("needs"), entry.get("board", False), entry.get("interrupts"),
                             entry.get("args", False), tuple(default_args), entry.get("group"),
                             tuple(entry.get("archive_flash", [])), tuple(entry.get("archive_info", [])),
                             entry.get("role"), tools)
        for template in (command.output, command.needs, *command.archive_flash, *command.archive_info):
            if template and FILE in placeholders(template):
                fail(path, where, "{file} is for the steps: not in output, needs, archive_flash or archive_info")
        for template, board_values in templates(command):
            for key in placeholders(template):
                set_name, _, field = key.partition(".")
                if not field and key in names:
                    continue
                if not field and key == FILE:
                    if command.needs is None:
                        fail(path, where, "uses {file} but has no needs: {file} is the file of needs")
                    continue
                if not field and key in BOARD_VALUES:
                    if board_values:
                        continue
                    fail(path, where, f"{{{key}}} is for the steps of a command with board = true")
                if field == PROGRAMMER and set_name == variant:
                    fail(path, where, f"{{{key}}}: programmer of a variant is for familiar, not a value of the steps")
                if field and set_name == variant:
                    missing = [v.name for v in sets[variant].values() if field not in v.values]
                    if missing:
                        fail(path, where, f"{{{key}}}: no '{field}' in variant {', '.join(missing)}")
                    continue
                usable = ", ".join(f"{{{b}}}" for b in names + ((FILE,) if command.needs else ()))
                extra = f", and the keys of the variant ({{{variant}.<key>}})" if variant else ""
                fail(path, where, f"unknown value {{{key}}} (known: {usable}{extra})")
        commands[name] = command
    return commands


def _keep(path, table):
    """The patterns of [archive] keep: the tags whose builds ok go to the archive by themselves (* and ?, as in
    file names)."""
    if not isinstance(table, dict):
        fail(path, "archive", "must be a table: [archive]")
    known(path, "[archive]", table, ("keep",))
    patterns = table.get("keep", [])
    if not isinstance(patterns, list) or not all(isinstance(p, str) and p for p in patterns):
        fail(path, "[archive]", 'keep is a list of patterns of tags, e.g. ["v*.*.*"]')
    for pattern in patterns:
        found = tags.control(pattern)
        if found:
            fail(path, "[archive]", f"keep: a pattern cannot hold a control character ({found})")
    return tuple(patterns)


def holds_home(folder):
    """Whether the home folder would go with this one: it is never an output, as outputs can be removed."""
    home = Path.home()
    return folder == Path("/") or folder == home or folder in home.parents


def _paths(path, table, folder, workdir, profile_paths, flag_paths, cwd):
    """({name: Path}, {name: source}): the default (builds), then [paths], the profile and --path, each over the
    one before. Relative to workdir, except --path: relative to the current folder."""
    paths, sources = {"builds": workdir / BUILDS}, {"builds": "default"}
    if not isinstance(table, dict):
        fail(path, "paths", "must be a table: [paths]")
    for source, values, base in (("project", table, workdir), ("profile", profile_paths or {}, workdir),
                                 ("--path", flag_paths or {}, cwd)):
        for name, value in values.items():
            where = {"project": "[paths]", "profile": "[paths] in the profile", "--path": "--path"}[source]
            if not KEY.fullmatch(name) or name in RESERVED:
                fail(path, where, f"invalid path name '{name}': lowercase letters, digits and _, not one of "
                     f"{', '.join(RESERVED)}")
            if not isinstance(value, str) or not value:
                fail(path, where, f"{name} must be a folder (a string)")
            for key in placeholders(value):
                if key not in ("project", "workdir"):
                    fail(path, where, f"{name}: unknown value {{{key}}} (in a path: {{project}}, {{workdir}})")
            value = expand(value, {"project": str(folder), "workdir": str(workdir)})
            paths[name] = Path(os.path.normpath(base / Path(value).expanduser()))
            sources[name] = source
    if holds_home(paths["builds"]):
        fail(path, f"builds ({sources['builds']})",
             f"{paths['builds']} is / or holds your home folder: give a folder for the builds only")
    return paths, sources


def output_problem(project, folder):
    """Why a folder may not be an output (None if it may): checked when the file is read and again on removal."""
    roots = (project.workdir, project.builds)
    if folder in roots or not any(root in folder.parents for root in roots):
        return "must be a folder inside workdir or builds (not one of them itself)"
    if folder == project.folder or folder in project.folder.parents or holds_home(folder):
        return "must not hold the project folder or your home folder"
    return None


def _check_outputs(project):
    for command in project.commands.values():
        if command.output is None:
            continue
        for variant in variants_of(project, command):
            problem = output_problem(project, output_path(project, command, variant))
            if problem:
                which = f" ({variant.name})" if variant else ""
                fail(project.path, f"command '{command.name}'", f"output {command.output}{which} {problem}")


def build(data, path, profile_paths=None, flag_paths=None, cwd=None):
    """The Project of a configuration file already checked by familiar.config.reading; profile_paths: [paths] of the
    profile, flag_paths: --path NAME=DIR of this run."""
    path = Path(path).resolve()
    folder = path.parent
    settings = data.get("project", {})
    if not isinstance(settings, dict):
        fail(path, "project", "must be a table: [project]")
    known(path, "[project]", settings, _PROJECT_KEYS)
    for key, value in settings.items():
        if not isinstance(value, str):
            fail(path, "[project]", f"{key} must be a string")
    workdir = (folder / settings.get("workdir", ".")).resolve()
    paths, sources = _paths(path, data.get("paths", {}), folder, workdir, profile_paths, flag_paths,
                            Path.cwd() if cwd is None else Path(cwd))
    card.check_wiring_folder(path, folder, paths, sources)
    sets = _variants(path, data.get("variants", {}))
    commands = read_commands(path, data.get("commands", []), sets, BUILTINS + tuple(paths))
    types = catalog.parse_types(path, data.get("types", []), "project")
    roles = catalog.parse_roles(path, data.get("roles", []))
    for set_name, variants in sets.items():
        for variant in variants.values():
            role = variant.values.get("role")
            if role is not None and roles and role not in roles:
                fail(path, f"variants.{set_name} '{variant.name}'",
                     f"no role '{role}' (roles: {', '.join(roles)})")
    for command in commands.values():
        if command.role is not None and roles and command.role not in roles:
            fail(path, f"command '{command.name}'", f"no role '{command.role}' (roles: {', '.join(roles)})")
    project = Project(path, folder, workdir, sets, commands, types, roles, paths["builds"], sources["builds"], paths,
                      sources, card.parse(path, settings, data.get("docs", []), data.get("devices", [])),
                      keep=_keep(path, data.get("archive", {})))
    _check_outputs(project)
    if "pipelines" not in settings:
        return project
    return replace(project, pipelines=pipeline.load(project, settings["pipelines"], BUILTINS + tuple(paths)))


def load(path, profile_paths=None, flag_paths=None, cwd=None):
    """The Project in a file, with its pipelines; ConfigError when anything in them is wrong. The rest: as in build."""
    return build(reading.load(path, "project"), path, profile_paths, flag_paths, cwd)
