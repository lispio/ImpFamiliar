# SPDX-License-Identifier: Apache-2.0
"""Where the builds are kept: the folder of the archive and what is wrong with it, the folder of one role and variant,
the builds in it, the oldest over the limit taken away, how many there are."""

import os
import re
import shutil

from ..common import paths

LIMIT = 25  # builds of one role and variant in current
CURRENT = "current"
NO_ROLE = "no-role"
NO_VARIANT = "no-variant"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def default_folder():
    """~/.local/share/familiar/archive: made by itself with the first build."""
    return paths.data_dir() / "archive"


def folder_problem(folder):
    """Why no build can be kept in the folder, as words that follow its path; None: it can be."""
    try:
        if not folder.exists():
            return "does not exist"
        if not folder.is_dir():
            return "is a file, not a folder"
    except PermissionError:
        return "cannot be read: no access"
    if not os.access(folder, os.W_OK | os.X_OK):
        return "cannot be written: no access"
    return None


def project_name(name):
    """The name of the folder of a project in the archive: what is not a letter, a digit, ., - or _ becomes -."""
    return _UNSAFE.sub("-", name).strip(".-") or "project"


def builds_dir(folder, project, role, variant):
    """The folder of the builds of one role and variant in current (not made yet); project: its name, as given."""
    return folder / project_name(project) / CURRENT / "builds" / (role or NO_ROLE) / (variant or NO_VARIANT)


def private_dirs(top, folder):
    """folder and every folder between top and it, each readable only by its owner when it is made."""
    path = top
    for part in folder.relative_to(top).parts:
        path = path / part
        path.mkdir(mode=0o700, exist_ok=True)


def builds(where):
    """The names of the builds in where, the oldest first; the ones not whole yet are not among them."""
    if not where.is_dir():
        return []
    return sorted(p.name for p in where.iterdir() if p.is_dir() and not p.name.startswith("."))


def trim(where, limit):
    """The oldest builds of where over limit removed: [their names]."""
    found = builds(where)
    gone = found[:-limit] if len(found) > limit else []
    for name in gone:
        shutil.rmtree(where / name)
    return gone


def count(folder, project):
    """The builds of a project in current: [{role, variant, builds}], by role and variant."""
    top = folder / project_name(project) / CURRENT / "builds"
    rows = []
    if not top.is_dir():
        return rows
    for role in sorted(p for p in top.iterdir() if p.is_dir()):
        for variant in sorted(p for p in role.iterdir() if p.is_dir()):
            rows.append({"role": role.name, "variant": variant.name, "builds": len(builds(variant))})
    return rows
