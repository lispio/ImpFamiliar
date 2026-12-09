# SPDX-License-Identifier: Apache-2.0
"""The TUI of familiar (Textual): a second view on the same actions as the command line (familiar.actions).

Textual is an optional dependency (pip install "imp-familiar[tui]"): nothing here is imported by the command line.
"""

from ..errors import EXIT_OK


def main(ctx):
    """Open the TUI for the run ctx; its exit code, when it is closed."""
    from .app import FamiliarApp

    FamiliarApp(ctx).run()
    return EXIT_OK
