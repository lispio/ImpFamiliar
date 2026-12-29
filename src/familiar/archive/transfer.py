# SPDX-License-Identifier: Apache-2.0
"""An entry of the archive (the folder of one build) copied to another part, checked: what is not whole never looks
like an entry, as its folder has a name that starts with a dot until it is; and the copies of a build that are not
the files its build.json says."""

import os
import shutil
from pathlib import Path

from .snapshot import copy_file, sha256
from .store import ArchiveError, private_dirs, record


def damaged(build):
    """The copies of a build (files/, config/) whose SHA-256 is not the one in its build.json, or that are not
    there: [names], in the order of build.json; [] when its build.json cannot be read."""
    found = record(build) or {}
    wrong = []
    for folder, key in (("files", "flash"), ("config", "info")):
        for entry in found.get(key, []):
            if not isinstance(entry, dict) or entry.get("missing") or not isinstance(entry.get("name"), str):
                continue
            name = entry["name"]
            path = build / folder / name
            if Path(name).name != name or not path.is_file() or sha256(path) != entry.get("sha256"):
                wrong.append(name)
    return wrong


def _copy_tree(source, temp):
    """Every folder and file of source in temp: {path in it: SHA-256}. A link or what is not a file is refused."""
    digests = {}
    for root, folders, files in os.walk(source):
        here = Path(root)
        for name in folders + files:
            if (here / name).is_symlink():
                raise ArchiveError(f"{(here / name).relative_to(source)} is a link: an entry holds only files")
        for name in folders:
            (temp / (here / name).relative_to(source)).mkdir(mode=0o700)
        for name in files:
            path = here / name
            if not path.is_file():
                raise ArchiveError(f"{path.relative_to(source)} is not a file")
            relative = path.relative_to(source)
            digests[relative] = copy_file(path, temp / relative)
    return digests


def copy(source, where, top):
    """A copy of the entry source in where (made inside top, each folder readable only by its owner), under the
    same name: written in .NAME.partial, every file read again and checked against what was read from source, then
    given its name. ArchiveError when it is there already or cannot be made whole; then nothing of it is left. The
    new folder."""
    name = source.name
    final = where / name
    private_dirs(top, where)
    if final.exists():
        raise ArchiveError(f"{name} is there already")
    temp = where / f".{name}.partial"
    try:
        temp.mkdir(mode=0o700)
    except FileExistsError:
        raise ArchiveError(f"a copy of {name} is being made, or one was stopped half way: {temp}") from None
    try:
        digests = _copy_tree(source, temp)
        for relative, digest in digests.items():
            if sha256(temp / relative) != digest:
                raise ArchiveError(f"{relative}: the copy is not the same as the file")
        if final.exists():
            raise ArchiveError(f"{name} is there already")
        os.rename(temp, final)
    except OSError as e:
        shutil.rmtree(temp, ignore_errors=True)
        raise ArchiveError(f"{name} cannot be copied: {e.strerror or e}") from None
    except ArchiveError:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return final
