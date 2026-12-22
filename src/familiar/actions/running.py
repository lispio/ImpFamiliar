# SPDX-License-Identifier: Apache-2.0
"""Running programs: the file of --save, and the end of a run (what the user is told, what goes to the log)."""

import shutil
from datetime import datetime
from pathlib import Path

from .. import runner
from ..config import paths


def _gib(size):
    return f"{size / 2**30:.1f} GiB"


def save_folder(ctx):
    """Where a save without a file goes: <profile>/ in [save] folder of the user configuration, or in the data
    folder (~/.local/share/familiar); not made yet."""
    return (ctx.save_folder or paths.data_dir()) / ctx.profile


def save_path(ctx, parts, given, taken=()):
    """The file of --save: the one given, or a new one named after parts (command, variant, board) and the time;
    with -2, -3, ... when there is one of the same second already, or in taken: given to another one, not there yet."""
    if given:
        return Path(given).expanduser()
    stamp = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    name = "-".join([p for p in parts if p] + [stamp])
    folder = paths.private_dir(save_folder(ctx))
    path, number = folder / f"{name}.log", 1
    while path.exists() or str(path) in taken:
        number += 1
        path = folder / f"{name}-{number}.log"
    return path


def warn_long_save(ctx, path, duration, endless):
    """One line before a save that may grow large: longer than [save] warn_after, or without an end."""
    if ctx.warn_after is None:
        return
    if duration is not None and duration > ctx.warn_after:
        why = "it may run for a long time (--duration is longer than [save] warn_after)"
    elif duration is None and endless:
        why = f"it never ends by itself and has no --duration: the file grows until you stop it ({ctx.ui.stop_key})"
    else:
        return
    free = shutil.disk_usage(path.parent).free
    ctx.ui.notice(f"warning: the saved output may grow large: {why}; free space there now: {_gib(free)}")
    ctx.log.warning("long save: %s", "longer than warn_after" if duration is not None else "no end")


def open_save(ctx, parts, given, duration, endless):
    """The save file of --save (None without it: given is None), with the warning of a long save."""
    if given is None:
        return None
    path = save_path(ctx, parts, given)
    save = runner.open_save_file(path)
    warn_long_save(ctx, path, duration, endless)
    ctx.ui.notice(f"saving the output to {path}")
    ctx.log.info("output saved to %s", path.name)
    ctx.log.debug("output path: %s", path)
    return save


def finish(ctx, kind, label, result, total, duration_text):
    """The end of a run (runner.Result): the user is told how it ended, unless it ended well, and it is logged."""
    if result.status == "failed":
        message = f"step {result.step} of {total} failed with exit code {result.code}" if total > 1 else (
            f"failed with exit code {result.code}")
        ctx.ui.notice(f"{label}: {message}")
        ctx.log.info("%s: %s: %s", kind, label, message)
    elif result.status == "stopped":
        ctx.ui.notice(f"{label}: stopped after {duration_text} (--duration)")
        ctx.log.info("%s: %s: stopped after %s (--duration), step %d of %d", kind, label, duration_text, result.step,
                     total)
    elif result.status == "interrupted":
        ctx.ui.notice(f"{label}: stopped ({ctx.ui.stop_key})")
        ctx.log.info("%s: %s: stopped by the user (%s), step %d of %d", kind, label, ctx.ui.stop_key, result.step,
                     total)
    else:
        ctx.log.info("%s: %s: done", kind, label)
