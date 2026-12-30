# SPDX-License-Identifier: Apache-2.0
"""Running the steps of a command.

The output of the programs goes to the terminal as it comes. With a save file it is also copied there, every
line with the time of the computer in front (ISO 8601, milliseconds), so a log of a board or a long test can be
analysed later against the real time. Without a save file the programs write to the terminal directly (colours
and interactive questions work as usual); with one they write to a pipe, so some programs drop their colours.

A time limit (--duration) stops the running program: first politely (SIGTERM), after 5 s for good (SIGKILL).
Ctrl+C stops it the same way, and so does a stop from a view (an Event, e.g. the key s of the TUI). None of them is
a failure of the program, so they have their own results. The programs it has started (west starts esptool) are
stopped with it: they would go on without it and keep the port of the board.

The TUI, and what works at once in a pipeline, take the output always through the pipe (direct=False): then programs
that ask questions themselves cannot be answered, and some drop their colours.
"""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .errors import FamiliarError, UsageError

_DURATION = re.compile(r"([1-9][0-9]*)([smhd])")
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
STOP_WAIT_S = 5
PROC = Path("/proc")
POLL_S = 0.1  # how often a running program is checked for a stop from the view


@dataclass(frozen=True)
class Result:
    status: str  # "ok", "failed", "stopped" (--duration) or "interrupted" (Ctrl+C, a stop from the view)
    step: int = 0  # the step (from 1) that failed or was stopped
    code: int | None = 0  # its exit code


def parse_duration(text):
    """Seconds of a duration: a whole number with s, m, h or d (30s, 15m, 2h, 2d)."""
    m = _DURATION.fullmatch(text or "")
    if not m:
        raise UsageError(f"invalid duration '{text}': a whole number with s, m, h or d, e.g. 30s, 15m, 2h, 2d")
    return int(m[1]) * _UNITS[m[2]]


class Both:
    """Several save files as one (the file of --save, build.log, the log of a step): what is written goes to each;
    their owners close them."""

    def __init__(self, *files):
        self.files = files

    def write(self, data):
        for f in self.files:
            f.write(data)

    def flush(self):
        for f in self.files:
            f.flush()


def both(*files):
    """The save file the output goes to: None when none is given, the one given, or Both of them."""
    given = [f for f in files if f is not None]
    return None if not given else given[0] if len(given) == 1 else Both(*given)


def open_save_file(path):
    """A new file readable only by the user; an existing file is never overwritten."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise UsageError(f"{path}: the file exists already; give another name") from None
    except OSError as e:
        raise FamiliarError(f"{path}: cannot be written ({e.strerror})") from None
    return os.fdopen(fd, "wb")


def stamp():
    """The time now, as it stands before every line of a saved output."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds").encode()


def _copy(stream, out, save):
    """The output of a program, line by line as it comes, to out and to the save file; in a thread of its own."""
    for line in iter(stream.readline, b""):
        out.write(line)
        out.flush()
        if save is not None:
            save.write(stamp() + b" " + line)
            save.flush()


def _processes():
    """The running processes: {pid: (pid of its parent, start time)}; empty without /proc. A pid is used again after
    its process ends, the pid with the start time is not."""
    found = {}
    for path in PROC.glob("[0-9]*/stat"):
        try:
            fields = path.read_text(errors="replace").rpartition(")")[2].split()  # the name before may have spaces
        except OSError:  # it has just ended
            continue
        if fields[0] != "Z":  # ended, its parent has not taken the exit code yet
            found[int(path.parent.name)] = (int(fields[1]), fields[19])
    return found


def _started_by(pid):
    """The programs a program has started, and those they have started: {pid: start time}."""
    processes = _processes()
    found, parents = {}, {pid}
    while parents:
        parents = {p for p, (parent, _) in processes.items() if parent in parents and p not in found}
        found.update((p, processes[p][1]) for p in parents)
    return found


def _still_running(started):
    processes = _processes() if started else {}
    return {pid: start for pid, start in started.items() if pid in processes and processes[pid][1] == start}


def _signal(pids, number):
    for pid in pids:
        try:
            os.kill(pid, number)
        except OSError:  # it has ended, or it belongs to another user (sudo)
            pass


def _stop(proc):
    """End the program and the programs it has started."""
    started = _started_by(proc.pid)  # before it ends: later nothing says whose they were
    deadline = time.monotonic() + STOP_WAIT_S
    proc.terminate()
    _signal(started, signal.SIGTERM)
    try:
        proc.wait(timeout=STOP_WAIT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    while (started := _still_running(started)) and time.monotonic() < deadline:
        time.sleep(POLL_S)
    _signal(started, signal.SIGKILL)


def _join(reader):
    """Wait for the rest of the output, not for ever: something the program left running may hold the pipe open."""
    if reader is not None:
        reader.join(timeout=STOP_WAIT_S)


def _wait(proc, deadline, stop):
    """The exit code of the program; "stopped" when the time is up, "interrupted" when the view stops it.
    Ctrl+C (KeyboardInterrupt) goes through to the caller."""
    while True:
        timeout = None if stop is None else POLL_S
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "stopped"
            timeout = remaining if timeout is None else min(timeout, remaining)
        if stop is not None and stop.is_set():
            return "interrupted"
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            continue


def run(steps, cwd, shell=False, low_priority=False, save=None, duration=None, out=None, stop=None, direct=True):
    """Run the steps one after another; the first that fails, or a stop, ends the run.
    out: where the output goes (default: stdout); stop: an Event a view sets to stop the run; direct: without a
    save, programs write to the terminal themselves (False: always through the pipe to out, and they have no input:
    the terminal belongs to the view, a program that reads would take its keys)."""
    out = sys.stdout.buffer if out is None else out
    deadline = time.monotonic() + duration if duration else None
    for number, step in enumerate(steps, 1):
        if stop is not None and stop.is_set():
            return Result("interrupted", number, None)
        options = {"cwd": cwd, "shell": shell}
        if low_priority:
            options["preexec_fn"] = lambda: os.nice(19)
        piped = save is not None or not direct
        if piped:
            options.update(stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if not direct:
            options["stdin"] = subprocess.DEVNULL
        try:
            proc = subprocess.Popen(step, **options)
        except FileNotFoundError:
            raise FamiliarError(f"step {number}: program not found: {step[0]}") from None
        except OSError as e:  # no right to run it, a script without #!, a folder it cannot start in
            raise FamiliarError(f"step {number}: cannot be started: {e.filename or step[0]} ({e.strerror})") from None
        reader = None
        if piped:
            reader = threading.Thread(target=_copy, args=(proc.stdout, out, save), daemon=True)
            reader.start()
        try:
            code = _wait(proc, deadline, stop)
            # Ctrl+C reaches the program first: a stop that comes right after its end is why it has failed.
            if code not in (0, "stopped", "interrupted") and stop is not None and stop.wait(POLL_S):
                code = "interrupted"
        except KeyboardInterrupt:
            code = "interrupted"
        if code in ("stopped", "interrupted"):
            _stop(proc)
            _join(reader)
            return Result(code, number, proc.returncode)
        _join(reader)
        if code != 0:
            return Result("failed", number, code)
    return Result("ok")
