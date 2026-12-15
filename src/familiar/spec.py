# SPDX-License-Identifier: Apache-2.0
"""The description of every command: its name, help, and parameters with their types and choices.

One description for both modes: the command line is built from it (familiar.cli), and so will be the forms of the
TUI, so a new command or option shows up in both without more work.
"""

from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Param:
    """One parameter: "name" is positional, "--name" an option. type bool makes an option a flag."""

    name: str
    help: str
    type: type = str
    choices: tuple | None = None
    default: object = None
    required: bool = False  # options only
    optional: bool = False  # positional: may be left out; option: its value may be left out (then "")
    many: bool = False  # positional: any number of values, also none (a list); option: may be repeated (a list)
    metavar: str | None = None


@dataclass(frozen=True)
class Command:
    name: str  # words, e.g. "profile list"
    help: str
    handler: Callable  # handler(ctx, args) -> exit code or None (0)
    params: tuple = field(default_factory=tuple)
    extra: bool = False  # takes arguments after -- (args.rest; None when there is no --)
