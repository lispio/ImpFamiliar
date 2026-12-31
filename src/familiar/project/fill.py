# SPDX-License-Identifier: Apache-2.0
"""A command filled in for one run: its values, its steps, the paths of its output, of the file it needs and of the
files of the archive; the variants it may run in."""

import os
import shlex
from pathlib import Path

from ..common.errors import UsageError
from ..common.template import expand, placeholders
from .model import BOARD_VALUES, FILE


def templates(command):
    """(template, whether the board values may be in it): the steps, then output, needs, default_args and the files
    of the archive."""
    for step in command.steps:
        yield from ((s, command.board) for s in ([step] if command.shell else step))
    yield from ((t, False) for t in (command.output, command.needs) if t)
    yield from ((t, False) for t in command.default_args + command.archive_flash + command.archive_info)


def paths_used(proj, command):
    """The names of the paths command uses (e.g. scripts, builds), in the order they first come in it."""
    found = []
    for template, _ in templates(command):
        for key in placeholders(template):
            if key in proj.paths and key not in found:
                found.append(key)
    return found


def uses(command, *names):
    """Whether command gives one of these values (e.g. "port": {port}) to what it runs."""
    return any(name in placeholders(template) for template, _ in templates(command) for name in names)


def role_of(command, variant):
    """The role of the board command is for in variant: that of the variant, or when it gives none, of the
    command; None: none."""
    return (variant.values.get("role") if variant else None) or command.role


def fits_board(command, tools):
    """Whether a board with these tools has all the tools of the command; a board or a command that says none, or a
    command that works on no board, fits any."""
    return not (command.board and tools and command.tools) or set(command.tools) <= set(tools)


def fits_variant(command, variant):
    """Whether the build of variant is flashed with one of the tools of the command; a variant (or None) or a command
    that says none fits any."""
    return not (variant and variant.programmer and command.tools) or bool(set(variant.programmer) & set(command.tools))


def needs_board(run):
    """Whether these arguments use a value of the board, like {port}: then the command works on one."""
    return any(key in BOARD_VALUES for argument in run for key in placeholders(argument))


def _values(project, command, variant):
    """The values every template of the command may use: the built-in ones, the paths, the keys of the variant."""
    cpus = os.cpu_count() or 1
    values = {"project": str(project.folder), "workdir": str(project.workdir), "cpus": str(cpus),
              "cpus_half": str(max(1, cpus // 2))}
    values.update({name: str(folder) for name, folder in project.paths.items()})
    if variant is not None:
        values.update({f"{command.variant}.{k}": v for k, v in variant.values.items()})
    return values


def values_for(project, command, variant=None, board=None, file=None):
    """The values of a run; board: those of BOARD_VALUES, for a command with board = true. A command with needs has
    {file}: the file of needs, or file when it is given (a copy of it in the archive). command None: the values of
    the project alone (the arguments of a script in a pipeline)."""
    values = _values(project, command, variant)
    if command is not None and command.needs is not None:
        values[FILE] = str(file if file is not None else needs_path(project, command, variant))
    if board is not None:
        values.update(board)
    return values


def variants_of(project, command):
    """Every Variant the command may run in; one None for a command without variants."""
    return project.variants[command.variant].values() if command.variant else (None,)


def choose_variant(project, command, name):
    """The variant a run of the command uses; UsageError if it needs one and gets none, or the other way round."""
    if command.variant is None:
        if name:
            raise UsageError(f"command '{command.name}' takes no variant")
        return None
    if not name:
        raise UsageError(f"command '{command.name}' needs a variant of '{command.variant}'; "
                         f"see: familiar run {command.name} --list")
    variants = project.variants[command.variant]
    if name not in variants:
        raise UsageError(f"no variant '{name}' of '{command.variant}'; see: familiar run {command.name} --list")
    return variants[name]


def resolve(project, command, variant=None, board=None, extra=None, file=None):
    """The steps with every value filled in: lists of arguments, or strings with shell. extra: the arguments
    after -- (None: default_args), at the end of the last step; file: for {file}, in place of the file of needs."""
    values = values_for(project, command, variant, board, file)
    added = list(extra) if extra is not None else [expand(a, values) for a in command.default_args]
    if command.shell:
        steps = [expand(step, values) for step in command.steps]
        if added:
            steps[-1] += " " + shlex.join(added)
        return steps
    steps = [[expand(argument, values) for argument in step] for step in command.steps]
    steps[-1] += added
    return steps


def _path(project, command, variant, template):
    path = Path(expand(template, _values(project, command, variant))).expanduser()
    return Path(os.path.normpath(project.workdir / path))


def output_path(project, command, variant=None):
    """The output folder of a command (and variant), absolute; None if the command has no output."""
    return None if command.output is None else _path(project, command, variant, command.output)


def needs_path(project, command, variant=None):
    """The file that must be there before the command runs, absolute; None if it needs none."""
    return None if command.needs is None else _path(project, command, variant, command.needs)


def archive_paths(project, command, variant=None):
    """The files of archive_flash and of archive_info, absolute: ([Path], [Path])."""
    return ([_path(project, command, variant, t) for t in command.archive_flash],
            [_path(project, command, variant, t) for t in command.archive_info])


def ready(project, command):
    """The variants (None for a command without variants) whose needs file exists: [(variant, its mtime)]."""
    found = []
    for variant in variants_of(project, command):
        path = needs_path(project, command, variant)
        if path is not None and path.is_file():
            found.append((variant, path.stat().st_mtime))
    return found


def show(step):
    """One step as a line to read (and to paste in a shell)."""
    return step if isinstance(step, str) else shlex.join(step)
