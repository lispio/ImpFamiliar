# SPDX-License-Identifier: Apache-2.0
"""The TUI application: the top bar, the panels (the boards; the commands, the scripts or the pipelines), the tabs with
the output of the runs, and the actions it runs. The menus, the keys and the dialogs are in modules of their own.

Everything works with the mouse and with the keyboard: a click, or Tab and Enter; Esc closes a menu or a dialog.
Every action runs in its own worker thread, several at once (not the same one twice): its questions come as dialogs
(TuiUi, one dialog at a time), its errors as notifications. A port is used by one action of this TUI at a time; a
monitor gives its port to another action after a yes.
A run works on what is highlighted in the panel shown: a command, its variant, and the board (for a command with
board = true); a script; or a pipeline.
The outputs are tiles in tabs (familiar.tui.tabs): 0 to 9 show a tab; s, x and t work on the tile chosen; z gives it
the window.

The modules: application (FamiliarApp), and the classes FamiliarApp is made of, one in each: details (Enter, the
history), boards, project (the project, the profile, the paths, the configuration), tabs (the tabs and their tiles)
and runs (a command, a script, a pipeline, the monitor).
"""
