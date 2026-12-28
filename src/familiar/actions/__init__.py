# SPDX-License-Identifier: Apache-2.0
"""The core of familiar: one function per command, the same for every view (the CLI and the TUI).

An action gets the Context of the run and plain values. It asks and tells the user only through ctx.ui, writes the
log of the profile and returns its result as data: what --json prints. It never prints, never reads the terminal
and never chooses an exit code: that is the part of the view. What an action returns is made into text by the
functions next to it (lines, summary, ...), for the command line and partly for the TUI.

Safety lives here, so no view can skip it: trust in the project configuration, the warning and the yes before an
action that interrupts a board, the "user action" lines in the log, no secrets in the log.

Every module of the actions is imported here, so a view reaches each one as familiar.actions.NAME.
"""

from . import archive, board, command, config, doctor, history, library, monitor, output  # noqa: F401
from . import pipeline_history, profile, project, role, run, running, script  # noqa: F401
from .pipeline import execution, listing, planning  # noqa: F401
