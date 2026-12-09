# SPDX-License-Identifier: Apache-2.0
"""The profiles: list, create, show."""

from .. import profiles
from ..errors import UsageError


def row(ctx, name):
    """A profile as data: its name, whether this run uses it, its file, project folder and configuration file."""
    settings = profiles.load(name).get("profile", {})
    return {
        "name": name,
        "active": name == ctx.profile,
        "file": str(profiles.path_of(name)),
        "project": settings.get("project"),
        "config": settings.get("config"),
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
