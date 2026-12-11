# SPDX-License-Identifier: Apache-2.0
"""familiar board monitor: what a board writes to its serial port, read only; a restart only when asked for."""

from .. import monitor as serial_monitor
from .. import project, runner
from ..errors import FamiliarError, UsageError
from . import board, history, running


def reset_warnings(how):
    """What the user must know before a reset (board.reset_of; None: no reset)."""
    if how == "rts":
        return ["--reset: familiar restarts the board right after it opens the port: what runs on the board stops, "
                "and the monitor shows its start from the first line."]
    if how is not None:
        return [f"--reset: familiar restarts the board with {project.show(list(how))} before it opens the port: what "
                "runs on the board stops (the first lines of its start may be missed)."]
    return []


def watch(ctx, board_name=None, role=None, port=None, baud=115200, reset=False, save=None, duration=None,
          duration_text=None, yes=False, also_extra=False, chosen=None, pipeline=None):
    """Show what the board writes, to ctx.ui.output, until the time is up ("stopped"), a stop ("interrupted") or
    the board goes away ("disconnected"). reset: restart it on purpose with the reset of its type, after a yes;
    save: the file of --save ("" for a new one, None without); also_extra: --extra. chosen: the board, when it is
    chosen already (pick.Target); pipeline: the name of the one this is a step of, which has asked before its first
    step."""
    if baud < 1:
        raise UsageError("--baud must be a positive number, e.g. 115200")
    chosen = chosen or board.target(ctx, None, board_name, role, port, also_extra)
    how = board.reset_of(ctx, chosen) if reset else None
    warnings = reset_warnings(how) if pipeline is None else []
    board.before_board(ctx, chosen, "Monitor with a reset" if how else "Monitor", warnings, yes)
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
    save_file = running.open_save(ctx, ("monitor", name), save, duration, True)
    ctx.ui.notice(f"monitor of {chosen.describe()} on {chosen.port.device}, {baud} baud; {ctx.ui.stop_key} ends it")
    ctx.log.info("monitor: %s", chosen.describe())
    try:
        with history.use(ctx, "monitor", chosen, pipeline=pipeline) as outcome:
            status = serial_monitor.run(opened, ctx.ui.output, save_file, duration, ctx.ui.stop)
            outcome["result"] = status
    finally:
        opened.close()
        if save_file is not None:
            save_file.close()
    if status == "disconnected":
        ctx.ui.notice(f"monitor: {chosen.describe()} went away (disconnected)")
        ctx.log.info("monitor: %s: disconnected", chosen.describe())
    elif status == "stopped":
        ctx.ui.notice(f"monitor: stopped after {duration_text} (--duration)")
        ctx.log.info("monitor: %s: stopped after %s (--duration)", chosen.describe(), duration_text)
    else:
        ctx.log.info("monitor: %s: ended (%s)", chosen.describe(), ctx.ui.stop_key)
    return status
