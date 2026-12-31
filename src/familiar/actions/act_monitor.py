# SPDX-License-Identifier: Apache-2.0
"""familiar board monitor: what a board writes to its serial port, read only; a restart only when asked for.

With reconnect it outlives its board: when the board goes away (a cable, a reset of a board whose USB is in the
processor itself), the monitor looks for it every RECONNECT_POLL_S and goes on when it is there again, on any port,
in the same save file, with the gap marked. Only the computer looks for the port, the board is not asked anything.
What the board writes before its port is open again is lost. The port is free meanwhile: something else may flash the
board, and the monitor goes on after that.

In a view with several actions at once (the TUI) it also gives its port to another one that needs it, e.g. a flash, and
goes on when that has ended, well or not. The whole action counts, not only its use of the port: a board that is flashed
connects again, maybe on another port, while the action still works with it.
"""

import time
from dataclasses import replace

from ..project import fill
from ..boards import monitor as serial_monitor, ports, usb
from ..common import runner
from ..common.errors import FamiliarError, UsageError
from . import act_board, act_history, act_running

RECONNECT_POLL_S = 0.1  # how often a monitor looks for its board
BUSY_POLL_S = 0.5  # the same, while something else uses its port: finding that out takes longer


def reset_warnings(how):
    """What the user must know before a reset (board.reset_of; None: no reset)."""
    if how == "rts":
        return ["--reset: familiar restarts the board right after it opens the port: what runs on the board stops, "
                "and the monitor shows its start from the first line."]
    if how is not None:
        return [f"--reset: familiar restarts the board with {fill.show(list(how))} before it opens the port: what "
                "runs on the board stops (the first lines of its start may be missed)."]
    return []


def _wait_for(ctx, chosen, baud, limit, ends):
    """Wait until the board is there again, its port is free and opens: (None, its Target now, the open port). Else
    (status, why, None): "stopped" at the time ends, "interrupted", or "disconnected" after limit seconds. limit,
    ends: None without one; why: what is wrong with the port, when it is there. While another action of this view has
    the port, the limit does not run."""
    until = None if limit is None else time.monotonic() + limit
    there, why, pause = True, "", RECONNECT_POLL_S  # there: the port was there at the last look
    while True:
        try:
            if ctx.ui.stop.wait(pause):
                return "interrupted", why, None
        except KeyboardInterrupt:
            return "interrupted", why, None
        now = time.monotonic()
        if ends is not None and now >= ends:
            return "stopped", why, None
        if ctx.ui.yielded_to():
            until, there = None if limit is None else now + limit, False
            continue
        if until is not None and now >= until:
            return "disconnected", why, None
        port, was_there = usb.find_again(chosen.port, chosen.board), there
        there, pause = port is not None, RECONNECT_POLL_S
        if port is None:
            why = ""
            continue
        if ctx.ui.port_users(port.device):
            until, there = None if limit is None else now + limit, False
            continue
        # A port that has just come, or that an action here has used, is free: opened at once, to lose little.
        users = [holder.name for holder in ports.holders(port.device)] if was_there else []
        try:
            if users:
                pause = BUSY_POLL_S
                raise FamiliarError(f"port {port.device} is in use by {', '.join(users)}")
            ctx.ui.take_port(port.device, [])
            try:
                return None, replace(chosen, port=port), serial_monitor.open_port(port.device, baud)
            except FamiliarError:
                ctx.ui.release_port(port.device)
                raise
        except FamiliarError as e:
            why = str(e)


def _waiting_text(ctx, chosen, limit_text, other):
    if other is not None:
        return (f"monitor: {chosen.describe()}: the port is given to {other}; the monitor goes on when that ends "
                f"({ctx.ui.stop_key} ends it)")
    text = f"monitor: {chosen.describe()} went away: waiting for it" + (f", at most {limit_text}" if limit_text else "")
    if not chosen.port.serial and not chosen.port.link:
        text += f"; it does not present itself, so any board on {chosen.port.device} is taken for it"
    return f"{text} ({ctx.ui.stop_key} ends it)"


def _mark_gap(save_file, text):
    """A line of familiar in the save file, so a gap in the time of its lines has its reason."""
    if save_file is not None:
        save_file.write(runner.stamp() + f" --- familiar: {text} ---\n".encode())
        save_file.flush()


def watch(ctx, board_name=None, role=None, port=None, baud=115200, reset=False, save=None, duration=None,
          duration_text=None, yes=False, also_extra=False, chosen=None, pipeline=None,
          reconnect=None, log=None):
    """Show what the board writes, to ctx.ui.output, until the time is up ("stopped"), a stop ("interrupted") or
    the board goes away ("disconnected"). reset: restart it on purpose with the reset of its type, after a yes;
    save: the file of --save ("" for a new one, None without); also_extra: --extra. chosen: the board, when it is
    chosen already (pick.Target); pipeline: the name of the one this is a step of, which has asked before its first
    step; reconnect: when the board goes away, wait for it and go on: None: no, the monitor ends; a time ("10s"): at
    most that long each time; "": [monitor] reconnect of the user configuration, or no limit. Then it also gives the
    port to another action of this view (ctx.ui.pause), and goes on after it. log: the log of the step of a
    pipeline, open, which gets what the board writes too."""
    if baud < 1:
        raise UsageError("--baud must be a positive number, e.g. 115200")
    limit_text = reconnect or ctx.reconnect
    limit = runner.parse_duration(limit_text) if reconnect is not None and limit_text else None
    chosen = chosen or act_board.target(ctx, None, board_name, role, port, also_extra)
    how = act_board.reset_of(ctx, chosen) if reset else None
    warnings = reset_warnings(how) if pipeline is None else []
    act_board.before_board(ctx, chosen, "Monitor with a reset" if how else "Monitor", warnings, yes)
    name = chosen.board.name if chosen.board else chosen.port.device.rsplit("/", 1)[-1]
    if how is not None:
        ctx.log.info("user action: reset of %s for the monitor", chosen.describe())
    if how is not None and how != "rts":
        step = [a.replace("{port}", chosen.port.device) for a in how]
        if runner.run([step], ctx.cwd, out=ctx.ui.output, stop=ctx.ui.stop, direct=ctx.ui.direct).status != "ok":
            raise FamiliarError(f"the reset of {chosen.describe()} failed: the monitor was not started")
    opened = serial_monitor.open_port(chosen.port.device, baud)
    if how == "rts":
        serial_monitor.reset_rts(opened)
    save_file = act_running.open_save(ctx, ("monitor", name), save, duration, True)
    saving = runner.both(save_file, log)
    ctx.ui.notice(f"monitor of {chosen.describe()} on {chosen.port.device}, {baud} baud; {ctx.ui.stop_key} ends it")
    ctx.log.info("monitor: %s", chosen.describe())
    ends, left, why = time.monotonic() + duration if duration else None, duration, ""
    try:
        with act_history.use(ctx, "monitor", chosen, pipeline=pipeline) as outcome:
            while True:
                status = serial_monitor.run(opened, ctx.ui.output, saving, left, ctx.ui.stop,
                                            ctx.ui.pause if reconnect is not None else None)
                if status not in ("disconnected", "paused") or reconnect is None:
                    break
                opened.close()  # at once: else the board may get another port
                ctx.ui.release_port(chosen.port.device)
                ctx.ui.pause.clear()  # after the release: nobody asks for the port any more
                gone, other = time.monotonic(), ctx.ui.yielded_to()
                _mark_gap(saving, f"the port is given to {other}" if other else "the board went away")
                ctx.ui.waiting(True, _waiting_text(ctx, chosen, limit_text, other))
                ctx.log.info("monitor: %s: %s", chosen.describe(),
                             f"waiting until {other} ends" if other else "disconnected, waiting for it")
                status, found, again = _wait_for(ctx, chosen, baud, limit, ends)
                if status is not None:
                    why = found
                    break
                chosen, opened, away = found, again, time.monotonic() - gone
                _mark_gap(saving, f"connected again after {away:.1f} s")
                ctx.ui.waiting(False, f"monitor: {chosen.describe()} is connected again on {chosen.port.device}, after "
                                      f"{away:.1f} s")
                ctx.log.info("monitor: %s: connected again after %.1f s", chosen.describe(), away)
                left = max(ends - time.monotonic(), 0.001) if ends is not None else None  # 0 would be: no end
            outcome["result"] = status
    finally:
        opened.close()
        if save_file is not None:
            save_file.close()
    if status == "disconnected" and reconnect is not None:
        ctx.ui.notice(f"monitor: {chosen.describe()} did not come back within {limit_text}"
                      + (f": {why}" if why else ""))
        ctx.log.info("monitor: %s: did not come back within %s", chosen.describe(), limit_text)
    elif status == "disconnected":
        ctx.ui.notice(f"monitor: {chosen.describe()} went away (disconnected)")
        ctx.log.info("monitor: %s: disconnected", chosen.describe())
    elif status == "stopped":
        ctx.ui.notice(f"monitor: stopped after {duration_text} (--duration)")
        ctx.log.info("monitor: %s: stopped after %s (--duration)", chosen.describe(), duration_text)
    else:
        ctx.log.info("monitor: %s: ended (%s)", chosen.describe(), ctx.ui.stop_key)
    return status
