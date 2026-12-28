# SPDX-License-Identifier: Apache-2.0
"""The profiles: list, create, show, the folders of their [paths]."""

from pathlib import Path

from ..project import loading, model
from ..config import profiles
from ..common.errors import UsageError


def row(ctx, name):
    """A profile as data: its name, whether this run uses it, its file, project folder and configuration file, and
    the folders of its [paths] ({name: folder})."""
    data = profiles.load(name)
    settings = data.get("profile", {})
    return {
        "name": name,
        "active": name == ctx.profile,
        "file": str(profiles.path_of(name)),
        "project": settings.get("project"),
        "config": settings.get("config"),
        "paths": dict(data.get("paths", {})),
    }


def list_all(ctx):
    return [row(ctx, name) for name in profiles.names()]


def create(ctx, name, project=None, project_config=None):
    path = profiles.create(name, project, project_config)
    ctx.log.info("profile created: %s", name)
    return {"name": name, "file": str(path)}


def show(ctx, name=None):
    """A profile (default: the one this run uses)."""
    name = name or ctx.profile
    profiles.check_name(name)
    if not profiles.exists(name):
        raise UsageError(f"no profile '{name}'; see: familiar profile list")
    return row(ctx, name)


def set_path(ctx, name, folder=None, clear=False):
    """A folder of [paths] in the profile of this run, e.g. scripts = ~/dev/scripts: over the one of the project
    configuration ({scripts} in its commands), for the next run (folder None and clear: taken away). The folder must
    be there; it is stored absolute. The log names the path, the folder only with --debug."""
    if not model.KEY.fullmatch(name) or name in model.BUILTINS + model.BOARD_VALUES:
        raise UsageError(f"invalid path name '{name}': lowercase letters, digits and _, not one of "
                         f"{', '.join(model.BUILTINS + model.BOARD_VALUES)}")
    if clear == (folder is not None):
        raise UsageError("give a FOLDER, or --clear")
    if folder is not None:
        folder = Path(folder).expanduser().resolve()
        if not folder.is_dir():
            raise UsageError(f"{folder}: no such folder")
        if name == "builds" and loading.holds_home(folder):
            raise UsageError(f"{folder} is / or holds your home folder: give a folder for the builds only")
        folder = str(folder)
    profiles.set_path(ctx.profile, name, folder)
    ctx.log.info("profile path %s: %s", "set" if folder else "cleared", name)
    if folder:
        ctx.log.debug("profile path %s = %s", name, folder)
    return {"profile": ctx.profile, "name": name, "path": folder}
