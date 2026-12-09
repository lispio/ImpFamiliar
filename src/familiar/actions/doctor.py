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
