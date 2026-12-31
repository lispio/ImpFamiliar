# SPDX-License-Identifier: Apache-2.0
"""Opening the TUI for a run (familiar tui). Textual is imported only here, when the TUI opens: the command line works
without it."""

import sys

from ..common.errors import EXIT_OK


def main(ctx):
    """Open the TUI for the run ctx; its exit code, when it is closed."""
    from .app.application import FamiliarApp

    from ..common import log

    app = FamiliarApp(ctx)
    try:
        app.run()
        problem = app.keep_theme()  # the colour theme chosen: for the next time
        if problem:
            print(f"familiar: the colour theme was not kept: {problem}", file=sys.stderr)
    finally:
        if app.ctx.log is not ctx.log:  # the log of the profile switched to (p)
            log.close(app.ctx.log)
    return app.return_code or EXIT_OK  # not 0 when the app ended with an error (a bug)
