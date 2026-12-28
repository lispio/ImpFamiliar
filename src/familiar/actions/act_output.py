# SPDX-License-Identifier: Apache-2.0
"""The outputs of the project's commands (builds): list them, remove them."""

import dataclasses
import os
import shutil
from datetime import datetime

from ..project import fill, loading
from ..common.errors import ConfigError, FamiliarError, UsageError
from . import act_config


def time_text(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def size(path):
    """Bytes of a file or a folder; links are not followed."""
    if path.is_symlink() or not path.is_dir():
        return path.lstat().st_size
    total = 0
    for folder, _, files in os.walk(path):  # does not follow links
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return total


def mib(size_bytes):
    return f"{size_bytes / 2**20:.1f} MiB"


def shown(proj, path):
    """A path for the user: relative to workdir when it is inside."""
    return str(path.relative_to(proj.workdir)) if proj.workdir in path.parents else str(path)


def command_of(proj, name):
    if name not in proj.commands:
        raise UsageError(f"no command '{name}' in {proj.path.name}; see: familiar run --list")
    return proj.commands[name]


def _with_output(proj, name):
    command = command_of(proj, name)
    if command.output is None:
        raise UsageError(f"command '{name}' has no output (output = \"...\" in {proj.path.name})")
    return command


def outputs(proj, command, variants=None):
    """Rows of the outputs of one command that exist (path: a Path); variants: only these (names)."""
    if command.variant:
        chosen = proj.variants[command.variant]
        variants = [chosen[n] for n in variants] if variants else list(chosen.values())
    else:
        variants = [None]
    rows = []
    for variant in variants:
        path = fill.output_path(proj, command, variant)
        if os.path.lexists(path):
            rows.append({"command": command.name, "variant": variant.name if variant else None, "path": path,
                         "size": size(path), "modified": time_text(path.lstat().st_mtime)})
    return rows


def line(proj, row):
    """One output for the user: command and variant, folder, size, time."""
    label = f"{row['command']} {row['variant'] or ''}".rstrip()
    return f"{label}  {shown(proj, row['path'])}  {mib(row['size'])}  modified {row['modified']}"


def list_all(ctx, command=None):
    """The outputs that exist: of one command, or of every command with an output."""
    proj = act_config.need_project(ctx)
    commands = [_with_output(proj, command)] if command else [
        c for c in proj.commands.values() if c.output is not None]
    return [row for c in commands for row in outputs(proj, c)]


def plan_remove(ctx, command=None, variants=(), all_=False):
    """The outputs a removal would take: some variants of a command, all of a command (all_), or all (all_)."""
    proj = act_config.need_project(ctx)
    if all_ and variants:
        raise UsageError("give the variants, or --all, not both")
    if command is None:
        if not all_:
            raise UsageError("give a COMMAND, or --all for the outputs of every command")
        return [row for c in proj.commands.values() if c.output is not None for row in outputs(proj, c)]
    chosen = _with_output(proj, command)
    if variants:
        if chosen.variant is None:
            raise UsageError(f"command '{chosen.name}' takes no variant")
        for name in variants:
            fill.choose_variant(proj, chosen, name)  # an unknown name is an error
        rows = outputs(proj, chosen, variants)
        missing = set(variants) - {r["variant"] for r in rows}
        for name in sorted(missing):
            ctx.ui.notice(f"{chosen.name} {name}: no output, nothing to remove")
        return rows
    if chosen.variant is not None and not all_:
        raise UsageError(f"give the variants of '{chosen.name}' to remove, or --all; "
                         f"see: familiar output list {chosen.name}")
    return outputs(proj, chosen)


def remove(ctx, rows, yes=False):
    """Remove the outputs of plan_remove: the project must be trusted, every folder is checked again, the user says
    yes. A link goes alone, not what it points to."""
    proj = act_config.need_project(ctx)
    act_config.ensure_trusted(ctx, proj, yes)
    real = dataclasses.replace(proj, builds=proj.builds.resolve())  # links in the way are followed for the check
    for row in rows:
        path = row["path"]
        problem = loading.output_problem(real, path.parent.resolve() / path.name)
        if problem:
            raise ConfigError(f"{shown(proj, path)}: an output {problem}: nothing was removed")
    total = sum(r["size"] for r in rows)
    listing = "\n".join(line(proj, r) for r in rows)
    question = f"Remove these {len(rows)} folder(s) ({mib(total)})? This cannot be undone."
    if not ctx.ui.confirm(question, [listing], yes):
        ctx.log.info("outputs not removed (the user said no)")
        raise FamiliarError("nothing was removed")
    for row in rows:
        path = row["path"]
        try:
            if path.is_symlink() or not path.is_dir():
                path.unlink()  # a link: only the link goes, not what it points to
            else:
                shutil.rmtree(path)
        except OSError as e:
            raise FamiliarError(f"{shown(proj, path)}: cannot be removed ({e.strerror})") from None
    names = ", ".join(f"{r['command']} {r['variant'] or ''}".rstrip() for r in rows)
    ctx.log.info("outputs removed: %s (%d folder(s), %s)", names, len(rows), mib(total))
    return rows
