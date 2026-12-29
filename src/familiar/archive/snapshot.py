# SPDX-License-Identifier: Apache-2.0
"""One build kept: its folder, not whole yet, then the copies of its files with their size and SHA-256, build.json, and
its own name."""

import hashlib
import json
import os
from datetime import datetime

from ..common import paths
from .store import private_dirs

SCHEMA = 1  # of build.json


def _highest(where, stamp):
    """The highest number of the entries of the same second in where (1: the one without -N, 0: none), also those
    not whole yet or being removed (.NAME.partial, .NAME.removing)."""
    highest = 0
    for entry in os.listdir(where):
        name = entry[1:].rsplit(".", 1)[0] if entry.startswith(".") else entry
        if name == stamp:
            highest = max(highest, 1)
        elif name.startswith(f"{stamp}-") and name[len(stamp) + 1:].isdigit():
            highest = max(highest, int(name[len(stamp) + 1:]))
    return highest


def start(folder, where, prefix, others=()):
    """A new entry in where (a build, from store.builds_dir, or a run of a pipeline; inside folder): (its folder, not
    whole yet; the name it gets, its ID). The name is PREFIX-TIME, with -2, -3, ... after the highest of the same
    second there and in others (other folders of the same builds: the ID of a build is never the one of another
    build of the project): a name is never given again, also when the oldest of that second is gone over the limit
    (the newest never goes). Its folder is taken with mkdir, which only one can do: two at once never get the same
    name in where."""
    private_dirs(folder, where)
    stamp = f"{prefix}-{datetime.now().strftime('%Y-%m-%dT%H-%M-%S')}"
    number = max([_highest(where, stamp)] + [_highest(other, stamp) for other in others if other.is_dir()]) + 1
    while True:
        name = stamp if number == 1 else f"{stamp}-{number}"
        temp = where / f".{name}.partial"
        if not (where / name).exists():
            try:
                temp.mkdir(mode=0o700)
            except FileExistsError:
                pass  # another build has taken it
            else:
                if not (where / name).exists():  # not made whole by another one just now
                    return temp, name
                temp.rmdir()
        number += 1


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def copy_file(source, target):
    """A copy readable only by its owner (target must not be there yet); the SHA-256 of what was read."""
    digest = hashlib.sha256()
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with source.open("rb") as f, os.fdopen(fd, "wb") as out:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    return digest.hexdigest()


def _free_name(folder, name):
    """name, or name-2.ext, name-3.ext, ... when a file of that name is in folder already."""
    path, number = folder / name, 1
    stem, dot, ext = name.rpartition(".")
    if not stem:  # .config, or no dot at all
        stem, dot, ext = name, "", ""
    while path.exists():
        number += 1
        path = folder / f"{stem}-{number}{dot}{ext}"
    return path


def _copies(files, folder):
    """Copies of files (Paths) in folder: [{name, path, size, sha256}], or {name, path, missing: true} for one that
    is not there; name: the one in folder."""
    rows = []
    for source in files:
        if not source.is_file():
            rows.append({"name": source.name, "path": str(source), "missing": True})
            continue
        paths.private_dir(folder)
        target = _free_name(folder, source.name)
        digest = copy_file(source, target)
        rows.append({"name": target.name, "path": str(source), "size": target.stat().st_size, "sha256": digest})
    return rows


def seal(temp, name, file, record):
    """Make an entry whole that was written in temp: record with the size of it all goes to file (run.json), then it
    gets its name. Its folder."""
    record = dict(record, size=paths.size(temp))
    paths.write_private(temp / file, json.dumps(record, indent=2) + "\n")
    final = temp.parent / name
    os.rename(temp, final)
    return final


def finish(temp, name, record, flash, info):
    """Make a build whole: copies of the files of flash (to files/) and info (to config/), their size and SHA-256 in
    record, the size of it all, build.json; then the build gets its name. Its folder."""
    record = dict(record, flash=_copies(flash, temp / "files"), info=_copies(info, temp / "config"))
    log = temp / "build.log"
    record["size"] = sum(r.get("size", 0) for r in record["flash"] + record["info"]) + (
        log.stat().st_size if log.is_file() else 0)
    paths.write_private(temp / "build.json", json.dumps(record, indent=2) + "\n")
    final = temp.parent / name
    os.rename(temp, final)
    return final
