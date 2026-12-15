# SPDX-License-Identifier: Apache-2.0
"""How familiar talks with the user while it works: questions, notices, the output of programs, a stop.

The core never prints and never reads the terminal itself: it gets a Ui. The CLI gives TerminalUi (the questions of
ask.py, notices on stderr, the output on stdout, Ctrl+C); the TUI gives a TuiUi to each of its actions
(familiar.tui.ui), with the same meaning. What works at once in one action gets a part of its Ui (PartUi).
"""

import sys
import threading
from typing import BinaryIO, Protocol

from . import ask
from .errors import FamiliarError


class Ui(Protocol):
    """What every view gives to the actions. They may call it from any thread (a TUI action has one of its own, and so
    has each part of a pipeline that works at once). The port methods are for a view with several actions at once: in
    the command line there is one, so they have nothing to do."""

    stop: threading.Event  # set by the view to stop a running program or monitor (as Ctrl+C does)
    pause: threading.Event  # set by the view: a monitor that can wait gives its port to another action
    direct: bool  # programs may write to the terminal themselves when nothing is saved (False: always to output)
    stop_key: str  # how the user stops a run in this view, for messages: "Ctrl+C", or the key of the TUI

    @property
    def output(self) -> BinaryIO:
        """Where the output of programs and of the monitor goes."""

    def confirm(self, question: str, details=(), yes: bool = False) -> bool:
        """Show the details (warnings, what would happen), then ask; yes: answered on purpose (--yes)."""

    def choose(self, question: str, options: list, hint: str) -> int:
        """The index of the option the user chooses; hint: how to say it without a question (CLI options)."""

    def notice(self, text: str) -> None:
        """A line for the user about what familiar does, not a result."""

    def waiting(self, on: bool, text: str) -> None:
        """The action waits for its board, which went away (on), or goes on with it again; text: for the user."""

    def port_users(self, device: str) -> list:
        """The other actions of this view that use the port now: [(name, yields)]; yields: a monitor, which
        gives the port up for another action and goes on when that ends."""

    def take_port(self, device: str, yielding: list) -> list:
        """The port is this action's until it ends; the actions named in yielding (told and agreed to)
        give it up first. The names of those that did; FamiliarError if another action has taken the port meanwhile."""

    def release_port(self, device: str) -> None:
        """The port is not this action's any more, before its end: the board went away, or another action wants it
        (pause) and has it from now on."""

    def yielded_to(self) -> str | None:
        """The action this one gave its port to, until that ends; then None."""

    def part(self, name: str, lock: threading.Lock, width: int = 0):
        """The Ui of one of several things that work at once in this action (a PartUi, or one like it): name: e.g. the
        board; lock: the same one for all of them; width: of the longest of their names."""


class TerminalUi:
    """The terminal: questions only with a terminal (else --yes or the option in the hint), notices on stderr."""

    def __init__(self):
        self.stop, self.pause = threading.Event(), threading.Event()
        self.direct = True  # colours and questions of the programs work as in the terminal
        self.stop_key = "Ctrl+C"
        self._out = None  # None: stdout

    def keep_stdout(self):
        """The output of programs goes to stderr: stdout is for the result alone (--json)."""
        self.direct, self._out = False, sys.stderr

    @property
    def output(self):
        return (self._out or sys.stdout).buffer

    def confirm(self, question, details=(), yes=False):
        for line in details:
            print(line, file=sys.stderr)
        return ask.confirm(question, yes)

    def choose(self, question, options, hint):
        return ask.choose(question, options, hint)

    def notice(self, text):
        print(f"familiar: {text}", file=sys.stderr)

    def waiting(self, on, text):
        self.notice(text)

    def port_users(self, device):
        return []  # one command per process: another familiar on the port is found by ports.holders

    def take_port(self, device, yielding):
        return []

    def release_port(self, device):
        pass

    def yielded_to(self):
        return None

    def part(self, name, lock, width=0):
        return PartUi(self, name, lock, width)


class _NamedLines:
    """A stream that writes whole lines to out, each with a name in front: "desk | Hello"."""

    def __init__(self, out, name, lock):
        self.out, self.name, self.lock, self.pending = out, f"{name} | ".encode(), lock, b""

    def write(self, data):
        *lines, self.pending = (self.pending + data).split(b"\n")
        if lines:
            with self.lock:
                for line in lines:
                    # A progress that rewrites its line (with \r) would erase the name: only its last state.
                    self.out.write(self.name + line.rstrip(b"\r").rpartition(b"\r")[2] + b"\n")
                self.out.flush()
        return len(data)

    def flush(self):
        pass

    def close(self):
        """The end: a line without its end is shown as it is."""
        if self.pending:
            self.write(b"\n")


class PartUi:
    """The Ui of one of several things that work at once in one action (a step of a pipeline on several boards): its
    lines go to those of ui with its name in front, a stop of ui stops them all. lock: the same one for all of them."""

    def __init__(self, ui, name, lock, width=0):
        self.ui, self.name, self.lock = ui, f"{name:<{width}}", lock
        self.stop, self.pause, self.stop_key = ui.stop, threading.Event(), ui.stop_key
        self.direct = False  # through the pipe: else no name could be put in front
        self.output = _NamedLines(ui.output, self.name, lock)

    def confirm(self, question, details=(), yes=False):
        if not yes:
            raise FamiliarError(f"{question} It cannot be asked while other boards work: "
                                + " ".join(details).removeprefix("familiar: "))
        with self.lock:
            return self.ui.confirm(question, details, yes)

    def choose(self, question, options, hint):
        raise FamiliarError(f"{question} It cannot be asked while other boards work: {hint}")

    def notice(self, text):
        with self.lock:
            self.ui.notice(f"{self.name} | {text}")

    def waiting(self, on, text):
        self.notice(text)

    def port_users(self, device):
        return self.ui.port_users(device)

    def take_port(self, device, yielding):
        return self.ui.take_port(device, yielding)

    def release_port(self, device):
        self.ui.release_port(device)

    def yielded_to(self):
        return self.ui.yielded_to()

    def part(self, name, lock, width=0):
        return PartUi(self, name, lock, width)

    def end(self, status):
        """It has ended; status: how, e.g. "ok" (the summary tells it here)."""
        self.output.close()
