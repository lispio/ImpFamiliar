# SPDX-License-Identifier: Apache-2.0
"""The TUI of familiar (Textual): a second view on the same actions as the command line (familiar.actions).

Textual is an optional dependency (pip install "imp-familiar[tui]"): nothing here is imported by the command line.
"""

from ..common.errors import EXIT_OK


def main(ctx):
    """Open the TUI for the run ctx; its exit code, when it is closed."""
    from .app import FamiliarApp

    from ..common import log

    app = FamiliarApp(ctx)
    try:
        app.run()
    finally:
        if app.ctx.log is not ctx.log:  # the log of the profile switched to (p)
            log.close(app.ctx.log)
    return app.return_code or EXIT_OK  # not 0 when the app ended with an error (a bug)
