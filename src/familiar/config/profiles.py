# SPDX-License-Identifier: Apache-2.0
"""Profiles: one named set of configuration per project, kept by the user.

A profile is ~/.config/familiar/profiles/<name>.toml:

    [familiar]
    format = "v1"

    [profile]
    project = "/path/to/the/project"      # optional: the profile is chosen by itself in this folder
    config = "/path/to/the/config.toml"   # optional: the project's configuration file, any name

    [paths]                                # optional: folders of the project, instead of its own ones
    builds = "/mnt/ssd/builds"

    [defined_roles]                        # optional: your roles, with what they mean (familiar role add)
    nexus = "the hub"
    node = ""

    [roles]                                # the role of each board in this project (familiar board role)
    nexus-desk = "nexus"
    xiao-1 = "node"

    [extra_roles]                          # optional: other roles of a board that has a role (--add-extra)
    xiao-1 = ["nexus"]

The roles a board may have are those of the project ([[roles]] in its configuration) and those defined here; with
none defined, any name. A board is chosen by its role (--role); an extra role counts only where it is asked for
(--extra). An extra role is never the role of the board, nor twice in the list.

familiar writes this file itself (profile create and path, role add, help and remove, board role, rename and remove):
changes by hand are kept, comments are not.

The profile "default" is made on the first run. Which profile a run uses is chosen on every run, never switched
globally, so several profiles can work at the same time (e.g. in two terminals):

    1. --profile NAME
    2. the environment variable FAMILIAR_PROFILE
    3. the profile whose project folder holds the current folder (the deepest one if several do)
    4. default_profile in ~/.config/familiar/config.toml
    5. default

Names: letters, digits, - and _ only (a name is part of a file name, e.g. the profile's log).
"""

from pathlib import Path

from ..config import reading, schema, writing
from ..config.schema import NAME
from ..common import paths
from ..common.errors import ConfigError, UsageError

DEFAULT = "default"
ENV = "FAMILIAR_PROFILE"


def check_name(name):
    if not NAME.fullmatch(name):
        raise UsageError(f"invalid profile name '{name}': use only letters, digits, - and _")


def folder():
    return paths.config_dir() / "profiles"


def path_of(name):
    return folder() / f"{name}.toml"


def names():
    """The profiles there are, by their files: a damaged one too."""
    if not folder().is_dir():
        return []
    return sorted(p.stem for p in folder().glob("*.toml") if NAME.fullmatch(p.stem))


def exists(name):
    return path_of(name).is_file()


def load(name):
    """The tables of a profile, as in its file, all of them checked; ConfigError when it is damaged or not there."""
    data = reading.load(path_of(name), "profile")
    folders = data.get("paths", {})
    if not isinstance(folders, dict) or not all(isinstance(v, str) for v in folders.values()):
        raise ConfigError(f'{path_of(name)}: [paths]: name = "folder", e.g. builds = "/mnt/ssd/builds"')
    roles = data.get("roles", {})
    if not isinstance(roles, dict):
        raise ConfigError(f"{path_of(name)}: roles must be a table: [roles]")
    for board, role in roles.items():
        if not NAME.fullmatch(board) or not isinstance(role, str) or not NAME.fullmatch(role):
            raise ConfigError(f"{path_of(name)}: [roles] {board}: board = \"role\", both letters, digits, - and _")
    defined = data.get("defined_roles", {})
    if not isinstance(defined, dict) or not all(NAME.fullmatch(r) and isinstance(h, str) for r, h in defined.items()):
        raise ConfigError(f'{path_of(name)}: [defined_roles]: role = "what it means" (may be ""), the role letters, '
                          "digits, - and _")
    extra = data.get("extra_roles", {})
    if not isinstance(extra, dict):
        raise ConfigError(f"{path_of(name)}: extra_roles must be a table: [extra_roles]")
    for board, listed in extra.items():
        where = f"{path_of(name)}: [extra_roles] {board}"
        if (not NAME.fullmatch(board) or not isinstance(listed, list)
                or not all(isinstance(r, str) and NAME.fullmatch(r) for r in listed)):
            raise ConfigError(f'{where}: board = ["role", ...], all letters, digits, - and _')
        if board not in roles:
            raise ConfigError(f"{where}: the board has no role in [roles]")
        if roles[board] in listed or len(set(listed)) != len(listed):
            raise ConfigError(f"{where}: an extra role is never the role of the board, nor twice in the list")
    return data


def _write(name, data):
    """The profile from its tables (profile, paths, defined_roles, roles, extra_roles); empty tables are left out."""
    lines = ["[familiar]", f"format = {writing.toml_string(schema.FORMAT_TEXT)}", ""]
    for table in ("profile", "paths", "defined_roles", "roles", "extra_roles"):
        values = data.get(table)
        if values:
            lines.append(f"[{table}]")
            lines += [f"{key} = {writing.toml_string(value)}" for key, value in values.items()]  # a list: a TOML array
            lines.append("")
    paths.write_private(path_of(name), "\n".join(lines))


def create(name, project=None, config_file=None):
    """Make a profile; paths are stored absolute. The file is readable only by the user."""
    check_name(name)
    if exists(name):
        raise UsageError(f"profile '{name}' already exists")
    settings = {}
    if project is not None:
        project = Path(project).expanduser().resolve()
        if not project.is_dir():
            raise UsageError(f"{project}: no such folder")
        settings["project"] = str(project)
    if config_file is not None:
        config_file = Path(config_file).expanduser().resolve()
        reading.load(config_file, "project")  # refuse a file that is not a valid project configuration
        settings["config"] = str(config_file)
    _write(name, {"profile": settings})
    return path_of(name)


def roles(name):
    """{board name: role} in a profile."""
    return dict(load(name).get("roles", {}))


def extra_roles(name):
    """{board name: [extra role, ...]} in a profile; a board without extra roles is not in it."""
    return {board: list(listed) for board, listed in load(name).get("extra_roles", {}).items() if listed}


def _set(name, table, board, value):
    """One entry of a table of a profile (board: its key, in [paths] the name of the path); value None (or an empty
    list) takes it away."""
    data = load(name)
    current = dict(data.get(table, {}))
    if value is None or value == []:
        current.pop(board, None)
    else:
        current[board] = value
    data[table] = dict(sorted(current.items()))
    _write(name, data)


def set_role(name, board, role):
    """Give a board its role in a profile; role None takes it away."""
    _set(name, "roles", board, role)


def defined_roles(name):
    """{role: what it means ("" when not said)}: the roles defined in a profile, in the order of the file."""
    return dict(load(name).get("defined_roles", {}))


def set_defined_role(name, role, meaning):
    """Define a role in a profile, or change what it means; meaning None takes the role away."""
    data = load(name)
    current = dict(data.get("defined_roles", {}))
    if meaning is None:
        current.pop(role, None)
    else:
        current[role] = meaning
    data["defined_roles"] = current  # in the order they were added
    _write(name, data)


def set_extra_roles(name, board, listed):
    """The extra roles of a board in a profile, in the order given; an empty list takes them away."""
    _set(name, "extra_roles", board, list(listed))


def set_path(name, path_name, folder):
    """A folder of [paths] in a profile, e.g. scripts (folder: an absolute path); folder None takes it away."""
    _set(name, "paths", path_name, folder)


def _load_all():
    """{name: data} of every profile, read before anything is written: a damaged file is an error while nothing has
    changed yet."""
    return {name: load(name) for name in names()}


def rename_board(old, new):
    """The roles of a board (main and extra) in every profile go to its new name."""
    for name, data in _load_all().items():
        moved = False
        for table in ("roles", "extra_roles"):
            current = dict(data.get(table, {}))
            if old in current:
                current[new] = current.pop(old)
                data[table] = dict(sorted(current.items()))
                moved = True
        if moved:
            _write(name, data)


def forget_board(board):
    """The roles of a board (main and extra) go from every profile."""
    for name, data in _load_all().items():
        if any(board in data.get(table, {}) for table in ("roles", "extra_roles")):
            for table in ("roles", "extra_roles"):
                data[table] = {b: v for b, v in data.get(table, {}).items() if b != board}
            _write(name, data)


def ensure_default():
    if not exists(DEFAULT):
        create(DEFAULT)


def _by_project(cwd):
    """The profile whose project folder holds cwd (the deepest one), or None."""
    cwd = Path(cwd).resolve()
    best, depth = None, -1
    for name in names():
        project = load(name).get("profile", {}).get("project")
        if not project:
            continue
        project = Path(project)
        if (project == cwd or project in cwd.parents) and len(project.parts) > depth:
            best, depth = name, len(project.parts)
    return best


def _named(name, source):
    check_name(name)
    if not exists(name):
        raise UsageError(f"no profile '{name}' ({source}); see: familiar profile list")
    return name


def select(flag, environ, cwd, user):
    """(profile name, why it was chosen) for one run."""
    if flag:
        return _named(flag, "--profile"), "--profile"
    if environ.get(ENV):
        return _named(environ[ENV], ENV), ENV
    by_project = _by_project(cwd)
    if by_project:
        return by_project, "project folder"
    default = user.get("familiar", {}).get("default_profile")
    if default:
        return _named(default, "default_profile in config.toml"), "default_profile"
    return DEFAULT, "default"
