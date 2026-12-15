# SPDX-License-Identifier: Apache-2.0
"""The core of familiar: one function per command, the same for every view (the CLI now, the TUI later).

An action gets the Context of the run and plain values. It asks and tells the user only through ctx.ui, writes the
log of the profile and returns its result as data: what --json prints. It never prints, never reads the terminal
and never chooses an exit code: that is the part of the view.

Safety lives here, so no view can skip it: trust in the project configuration, the warning and the yes before an
action that interrupts a board, the "user action" lines in the log, no secrets in the log.
"""

from . import board, config, doctor, history, library, monitor, output, pipeline, pipeline_history  # noqa: F401
from . import profile, project, run, running, script  # noqa: F401
