# SPDX-License-Identifier: Apache-2.0
"""The core of familiar: one function per command, the same for every view (the CLI and the TUI).

An action gets the Context of the run and plain values. It asks and tells the user only through ctx.ui, writes the
log of the profile and returns its result as data: what --json prints. It never prints, never reads the terminal
and never chooses an exit code: that is the part of the view. What an action returns is made into text by the
functions next to it (lines, summary, ...), for the command line and partly for the TUI.

Safety lives here, so no view can skip it: trust in the project configuration, the warning and the yes before an
action that interrupts a board, the "user action" lines in the log, no secrets in the log.

Every module of the actions has the prefix act_ (act_board, act_doctor, act_pipeline, ...): it is named for its
group of commands, and the prefix keeps it apart from the package of its topic (familiar.boards, familiar.utils.doctor)
and from a variable of the same name. Every module is imported here, so a view reaches each one as
familiar.actions.act_NAME.
"""

from . import act_archive, act_board, act_command, act_config, act_doctor, act_history  # noqa: F401
from . import act_library, act_monitor, act_output, act_pipeline_history, act_profile  # noqa: F401
from . import act_project, act_role, act_run, act_running, act_script  # noqa: F401
from .act_pipeline import execution, listing, planning  # noqa: F401
