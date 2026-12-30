# SPDX-License-Identifier: Apache-2.0
"""familiar doctor: is the environment ready? It changes nothing and runs no program."""

from ..utils import doctor as checks


def check(ctx):
    """The findings (familiar.utils.doctor.Finding), each ok, info, warning or problem; the counts go to the log."""
    found = checks.run(ctx)
    problems = sum(f.status == "problem" for f in found)
    warnings = sum(f.status == "warning" for f in found)
    ctx.log.info("doctor: %d problem(s), %d warning(s)", problems, warnings)
    for f in found:
        if f.status in ("problem", "warning"):
            ctx.log.debug("doctor: %s: %s", f.status, f.message)
    return found


def summary(found):
    """The counts in one line (the command line and the TUI)."""
    problems = sum(f.status == "problem" for f in found)
    warnings = sum(f.status == "warning" for f in found)
    if problems or warnings:
        return f"{problems + warnings} to look at: {problems} problem(s), {warnings} warning(s)"
    return "all OK"


def lines(found):
    """The findings as lines to read (the command line): each with its hint, then the counts."""
    return [f"{f.status:<8} {f.message}" + (f"; {f.hint}" if f.hint and f.status != "ok" else "")
            for f in found] + [summary(found)]
