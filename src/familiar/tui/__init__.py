# SPDX-License-Identifier: Apache-2.0
"""The TUI of familiar (Textual): a second view on the same actions as the command line (familiar.actions).

Textual is an optional dependency (pip install "imp-familiar[tui]"): nothing here is imported by the command line.
"""

from ..errors import FamiliarError


def main(ctx):
    """Open the TUI for the run ctx; its exit code."""
    raise FamiliarError("the TUI is not built yet")
