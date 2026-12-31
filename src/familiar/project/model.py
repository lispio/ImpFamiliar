# SPDX-License-Identifier: Apache-2.0
"""What a project configuration is made of, once it is read: Project, its variants (Variant) and commands (CommandDef),
and the names of the values a command may use."""

import re
from dataclasses import dataclass
from pathlib import Path

KEY = re.compile(r"[a-z][a-z0-9_]*")
BUILTINS = ("project", "workdir", "cpus", "cpus_half")
BUILDS = "build"
PATH_SOURCES = ("default", "project", "profile", "--path")
BOARD_VALUES = ("port", "board", "role", "probe")  # in the steps of a command with board = true
FILE = "file"  # in the steps of a command with needs: the file of needs, or its copy in the archive
RESERVED = BUILTINS + BOARD_VALUES + (FILE,)  # the names of values: no path may have one


@dataclass(frozen=True)
class Variant:
    """What a command is run for, one entry of [[variants.SET]]."""

    name: str
    help: str
    values: dict  # every key of the entry, name and help included, without programmer
    programmer: tuple = ()  # the tools its build is flashed with, e.g. ("stlink",); (): not said (fill.fits_variant)


@dataclass(frozen=True)
class CommandDef:
    """One entry of [[commands]], as written: its templates are filled in by familiar.project.fill."""

    name: str
    help: str
    variant: str | None  # the set of variants it needs
    steps: tuple  # tuples of argument templates, or template strings with shell
    shell: bool
    low_priority: bool
    endless: bool  # never ends by itself (a monitor, tail -f)
    output: str | None = None  # template: the folder it makes
    needs: str | None = None  # template: a file that must exist before it runs
    board: bool = False  # runs on a board: --board, --role or --port; values {port}, {board}, {role}, {probe}
    interrupts: str | None = None  # what happens to the board: shown, and asked before it runs
    args: bool = False  # takes arguments after --
    default_args: tuple = ()  # templates: the arguments when none are given
    group: str | None = None  # the section it is shown in (familiar run, the TUI); None: none given
    archive_flash: tuple = ()  # templates: the files to flash, kept in the archive (files/) after every run
    archive_info: tuple = ()  # templates: the files that say how it was built, kept in the archive (config/)
    role: str | None = None  # the role of the board it is for, when its variant gives none (fill.role_of)
    tools: tuple = ()  # the tools it needs on its board, e.g. ("west", "jlink"); (): any board (fill.fits_board)


@dataclass(frozen=True)
class Project:
    """A project configuration, checked; folder: the one of its file, workdir: the one its commands run in."""

    path: Path
    folder: Path
    workdir: Path
    variants: dict  # set name -> {variant name -> Variant}
    commands: dict  # command name -> CommandDef
    types: dict  # board type name -> familiar.boards.catalog.BoardType
    roles: dict  # role name -> help; empty: any role name
    builds: Path = None  # where builds go (the path "builds")
    builds_from: str = "default"  # one of PATH_SOURCES
    paths: dict = None  # name -> Path
    paths_from: dict = None  # name -> one of PATH_SOURCES
    card: object = None  # familiar.project.card.Card: what the project says of itself
    pipelines: object = None  # familiar.project.pipeline.Pipelines: the file of the pipelines; None: there is none
    keep: tuple = ()  # [archive] keep: the patterns of the tags whose builds go to the archive by themselves
