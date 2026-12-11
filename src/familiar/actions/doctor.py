# SPDX-License-Identifier: Apache-2.0
"""familiar doctor: is the environment ready? It changes nothing and runs no program."""

from .. import doctor as checks


def check(ctx):
    """The findings (familiar.doctor.Finding), each ok, info, warning or problem; the counts go to the log."""
    found = checks.run(ctx)
    problems = sum(f.status == "problem" for f in found)
    warnings = sum(f.status == "warning" for f in found)
    ctx.log.info("doctor: %d problem(s), %d warning(s)", problems, warnings)
    for f in found:
        if f.status in ("problem", "warning"):
            ctx.log.debug("doctor: %s: %s", f.status, f.message)
    return found


def lines(found):
    """The findings as lines to read (the command line and the TUI): each with its hint, then the counts."""
    problems = sum(f.status == "problem" for f in found)
    warnings = sum(f.status == "warning" for f in found)
    shown = [f"{f.status:<8} {f.message}" + (f"; {f.hint}" if f.hint and f.status != "ok" else "") for f in found]
    if problems or warnings:
        shown.append(f"{problems + warnings} to look at: {problems} problem(s), {warnings} warning(s)")
    else:
        shown.append("all OK")
    return shown
