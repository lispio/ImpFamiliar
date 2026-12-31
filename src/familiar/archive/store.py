# SPDX-License-Identifier: Apache-2.0
"""Where the builds are kept: the folder of the archive and what is wrong with it, the folders of a project, of its two
parts (current and archive) and of one role and variant, the builds in it, the oldest over the limit of current
taken away, an entry removed, how many there are and their size, what the build.json of a build says, and
build.json written again (a new tag)."""

import json
import os
import re
import shutil

from ..common import paths

LIMIT = 25  # builds of one role and variant in current; the archive itself has no limit
RUN_LIMIT = 25  # runs of one pipeline in current, with their builds
CURRENT = "current"  # the last builds, LIMIT of each role and variant
ARCHIVE = "archive"  # the builds you keep: copies from current, no limit
PARTS = (CURRENT, ARCHIVE)
PIPELINES = "pipelines"  # next to builds in each part: the runs of the pipelines, with their own builds
RUN_PREFIX = "run."  # of the ID of a run of a pipeline, run.NAME-TIME: never taken for the ID of a build
NO_ROLE = "no-role"
NO_VARIANT = "no-variant"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_STAMP = re.compile(r"(\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d)(?:-(\d+))?$")  # the end of the name of a build


class ArchiveError(Exception):
    """A copy that could not be made whole, or an entry that cannot be removed; the words say why."""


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


def project_dir(folder, project):
    """The folder of a project in the archive (not made yet); project: its name, as given."""
    return folder / project_name(project)


def part_dir(folder, project, part):
    """The folder of one part of a project (CURRENT or ARCHIVE), not made yet."""
    return project_dir(folder, project) / part


def current_dir(folder, project):
    """The folder current of a project: its last builds, LIMIT of each role and variant."""
    return part_dir(folder, project, CURRENT)


def archive_dir(folder, project):
    """The folder archive of a project: the builds kept for good, copies from current."""
    return part_dir(folder, project, ARCHIVE)


def builds_dir(folder, project, role, variant, part=CURRENT):
    """The folder of the builds of one role and variant in a part (not made yet)."""
    return part_dir(folder, project, part) / "builds" / (role or NO_ROLE) / (variant or NO_VARIANT)


def pipelines_dir(folder, project, pipeline, part=CURRENT):
    """The folder of the runs of one pipeline in a part (not made yet)."""
    return part_dir(folder, project, part) / PIPELINES / pipeline


def run_builds_dir(run, role, variant):
    """The folder of the builds of one role and variant that a run of a pipeline (its folder) made."""
    return run / "builds" / (role or NO_ROLE) / (variant or NO_VARIANT)


def private_dirs(top, folder):
    """folder and every folder between top and it, each readable only by its owner when it is made."""
    path = top
    for part in folder.relative_to(top).parts:
        path = path / part
        path.mkdir(mode=0o700, exist_ok=True)


def order(name):
    """The place of a build by its time and its number in that second (-2, -10 after -9), whatever its prefix."""
    m = _STAMP.search(name)
    return (m[1], int(m[2] or 1), name) if m else ("", 0, name)


def builds(where):
    """The names (the IDs) of the builds in where, the oldest first; the ones not whole yet are not among them."""
    if not where.is_dir():
        return []
    return sorted((p.name for p in where.iterdir() if p.is_dir() and not p.name.startswith(".")), key=order)


def remove(entry):
    """Remove an entry (the folder of a build): it gets the name .NAME.removing first, so one removed half way is
    never taken for one that is whole. A link, or what is not a folder, is refused; ArchiveError says why."""
    if entry.is_symlink() or not entry.is_dir():
        raise ArchiveError(f"{entry.name} is not the folder of a build")
    gone = entry.parent / f".{entry.name}.removing"
    try:
        os.rename(entry, gone)
        shutil.rmtree(gone)
    except OSError as e:
        raise ArchiveError(f"{entry.name} cannot be removed: {e.strerror or e}") from None


def trim(where, limit):
    """The oldest builds (or runs) of where over limit removed: [their names]."""
    found = builds(where)
    gone = found[:-limit] if len(found) > limit else []
    for name in gone:
        remove(where / name)
    return gone


def _role_groups(top):
    if not top.is_dir():
        return []
    return [(role.name, variant.name, variant) for role in sorted(p for p in top.iterdir() if p.is_dir())
            for variant in sorted(p for p in role.iterdir() if p.is_dir())]


def groups(folder, project, part=CURRENT, runs=False):
    """The folders of the roles and variants of a project in a part: [(role, variant, folder)], in their order;
    runs: also those in the runs of its pipelines, after them (a role and variant may be there more than once)."""
    found = _role_groups(part_dir(folder, project, part) / "builds")
    if runs:
        for _, where in run_groups(folder, project, part):
            for run in builds(where):
                found += _role_groups(where / run / "builds")
    return found


def run_groups(folder, project, part=CURRENT):
    """The folders of the pipelines of a project in a part, with their runs: [(pipeline, folder)], in their order."""
    top = part_dir(folder, project, part) / PIPELINES
    if not top.is_dir():
        return []
    return [(p.name, p) for p in sorted(top.iterdir()) if p.is_dir() and not p.is_symlink()]


def run_of(build):
    """The folder of the run of a pipeline a build is in (<run>/builds/<role>/<variant>/<ID>), None: one of its
    own."""
    up = build.parents
    return up[3] if len(up) > 5 and up[2].name == "builds" and up[5].name == PIPELINES else None


def run_builds(run):
    """The builds in a run of a pipeline: [their folders], by role and variant, the oldest first in each."""
    return [where / build for _, _, where in _role_groups(run / "builds") for build in builds(where)]


def find_run(folder, project, ident, part=CURRENT):
    """The runs of the pipelines of a project in a part with this ID: [(pipeline, its folder)]."""
    if not ident or ident.startswith(".") or "/" in ident:
        return []
    return [(pipeline, where / ident) for pipeline, where in run_groups(folder, project, part)
            if (where / ident).is_dir() and not (where / ident).is_symlink()]


def count_runs(folder, project, part=CURRENT):
    """The runs of the pipelines of a project in a part: [{pipeline, runs, size}], size in bytes, their builds in."""
    return [{"pipeline": pipeline, "runs": len(builds(where)), "size": paths.size(where)}
            for pipeline, where in run_groups(folder, project, part)]


def count(folder, project, part=CURRENT):
    """The builds of a project in a part: [{role, variant, builds, size}], by role and variant; size in bytes."""
    return [{"role": role, "variant": variant, "builds": len(builds(where)), "size": paths.size(where)}
            for role, variant, where in groups(folder, project, part)]


def find(folder, project, ident, part=CURRENT):
    """The builds of a project in a part with this ID, also those in the runs of its pipelines: [(role, variant, its
    folder)]; one, as an ID is never the one of another build, unless a folder was copied by hand."""
    if not ident or ident.startswith(".") or "/" in ident:
        return []
    return [(role, variant, where / ident) for role, variant, where in groups(folder, project, part, runs=True)
            if (where / ident).is_dir() and not (where / ident).is_symlink()]


def record(build, file="build.json"):
    """What the build.json of a build (or the run.json of a run: file) says, as a dict; None: it is not there,
    cannot be read or is not an object."""
    try:
        data = json.loads((build / file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def run_record(run):
    """What the run.json of a run of a pipeline says (as record)."""
    return record(run, "run.json")


def write_record(build, data):
    """Write the build.json of a build again, whole: to .build.json.partial first, then it takes the place of the old
    one, so a stop half way leaves the old one. OSError when it cannot be written."""
    temp = build / ".build.json.partial"
    try:
        paths.write_private(temp, json.dumps(data, indent=2) + "\n")
        os.replace(temp, build / "build.json")
    except OSError:
        temp.unlink(missing_ok=True)
        raise
