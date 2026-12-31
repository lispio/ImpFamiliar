# SPDX-License-Identifier: Apache-2.0
"""What the window Keys (F1) says: every key and what it does."""

from .info import Row, Section


def _keys(title, *rows):
    return Section(title, tuple(Row(key, what, kind="name") for key, what in rows))


KEYS = (  # a tab for each
    _keys("General",
          ("q", "quit (Ctrl+Q too); asks first while something runs or a tile is open: what it shows goes "
                "with familiar, only a save keeps it"),
          ("F1", "this window"),
          ("F2", "the menu (Right or Enter: go in, Left: back)"),
          ("F5", "refresh the boards, what is built, the scripts, and how the pipelines ended last (the boards also by "
                 "themselves: [tui] boards_refresh, 2s if not set); after a change in a configuration file: the menu "
                 "Settings, Check the configuration"),
          ("p", "switch the profile, in this TUI only (not while an action runs)"),
          ("Ctrl+P", "the command palette of Textual, the library the TUI is made with: its commands (Theme, Keys, "
                     "Maximize, Screenshot, Quit) and the colour themes come with Textual; familiar only keeps the "
                     "theme chosen, for the next time ([tui] theme)"),
          ("b", "the builds and the runs of the pipelines kept in the archive, of current and of the archive (also the "
                "menu Project)"),
          ("B", "the next tab of the panel Builds (Shift+b; a click on its title too): All (every build in "
                "current), Single (the builds of their own), Pipelines (the builds of runs); Single and Pipelines "
                "show those of the highlighted board of your collection: kept by a run on it, kept for it "
                "(--for), or flashed on it from the archive (its history); every build when no such board is "
                "highlighted"),
          ("Up, Down", "the row before, the next row in a panel"),
          ("Tab", "the next item (Shift+Tab: the one before)"),
          ("Enter", "open a menu, choose an item; on a board, a command, a script, a pipeline or a build: its details "
                    "(a double click too)"),
          ("Esc", "close a menu or a dialog"),
          ("Mouse", "click the menu, the tabs, the profile and the project at the top, the items and the keys at the "
                    "bottom")),
    _keys("Run",
          ("c", "the panel of the commands, then of the scripts, then of the pipelines (a click on its title too); r, "
                "R, d and Enter work on what it shows; under the scripts: what the highlighted one says of itself at "
                "its start; under the pipelines: the steps"),
          ("r", "run the highlighted command: its highlighted variant, on the highlighted board; or the script; or the "
                "pipeline, on the boards with the roles of its steps (asks once, before the first step)"),
          ("R", "run it with options (Shift+r): the arguments after -- (args = true), save the output, stop after a "
                "time, the tag of the build it keeps (archive_flash or archive_info); a pipeline: the tag of the run "
                "and of its builds, and a copy of the run to the archive at its end; then Run or Dry run"),
          ("d", "dry run: what would run, in a new tile; nothing runs"),
          ("e", "change the highlighted command or pipeline (also in its details, and the menu Project): its "
                "window, filled in; Save shows the lines that change and asks; a command with several steps or "
                "a shell: in the file"),
          ("Delete", "in the panels Commands and Pipelines: take the highlighted one out of its file (asks "
                     "first; a pipeline that runs it is a warning); its history stays"),
          ("s", "stop the action of the tile chosen (a pipeline on several boards at once has a tile for "
                "each: any of them that runs stops it all)")),
    _keys("Boards",
          ("Right, Left", "open, close a board with several ports or linked devices (▸; a click on it too): a row for "
                          "each port. m and o on a port: the monitor of this port; the other keys: the whole board"),
          ("m", "the monitor of the highlighted board (the port set for it), in a new tile (it never restarts the "
                "board); when the board goes away, it waits (↻) and goes on when it is back ([monitor] reconnect: at "
                "most how long); a flash of the board: it waits too, and goes on after it"),
          ("M", "the monitor with a restart of the board first (asks; Shift+m)"),
          ("o", "the monitor with options: save the output, stop after a time, a restart first"),
          ("a", "add the highlighted unknown board to your collection, with a role; one that does not present itself: "
                "with its identifier (Read id reads it)"),
          ("Enter", "its details: its roles, its note, its name, its ports and linked devices, a new command (a flash; "
                    "any other: the menu Project, New command); of an unknown one: add it, or link it with a board you "
                    "have"),
          ("i", "in the details: show the identifier"),
          ("h", "the history of the highlighted board (also in its details): in this project, and full; of all the "
                "boards, and of the pipelines: the menu Boards"),
          ("Delete", "remove the highlighted board from your collection (asks first)")),
    _keys("Builds",
          ("Space", "in the panel Builds (while it has the focus) and in the window Builds (b): mark the highlighted "
                    "build or run, again Space: take the mark away (●); a and Delete work on the marked ones, none: "
                    "on the highlighted one"),
          ("a", "copy to the archive, each copy checked; one in the archive already is left out, a build of a run "
                "goes with its run (familiar archive add RUN)"),
          ("Delete", "remove from current, or from the archive (its tabs in the window); asks first, Cancel has the "
                     "focus. In current, when one is not in the archive: Copy to the archive first, then it is "
                     "removed; when a copy fails, nothing is removed"),
          ("t", "the tag of the highlighted build, in current and in the archive (empty: the tag is taken away); a "
                "tag of [archive] keep copies the build to the archive. A run gets its tag when it runs"),
          ("f", "flash the highlighted build, from current or the archive, on the highlighted board, with a command "
                "that can (needs and {file}; asked when several can); the questions before are those of familiar "
                "archive flash; the output is in a tile of Main, or of its tab with the outputs in tabs")),
    _keys("View",
          ("0 to 9", "show a tab (a click on its name at the top too): 0 is Main, with the panels; a pipeline has a "
                     "tab of its own. The dot of a tab: something runs in it; red: something failed (it blinks until "
                     "you go there). The menu View, Outputs in tabs, or in Main: a new output in a tab for each "
                     "command (its variant too), you stay where you are; kept in config.toml ([tui] outputs)"),
          ("Click", "on a tile: chooses it (Tab too)"),
          ("t", "move the tile chosen to another tab, or to a new one; what runs in it goes on (the name of a tab: the "
                "menu View, Rename the tab)"),
          ("z", "zoom: the tile chosen in the whole window, again z: back; the other actions go on, the keys "
                "of the panels (r, d, m, a, ...) do nothing meanwhile"),
          ("x", "close the tile chosen (not while it runs); a tab goes with its last one. On a tab with a view "
                "(Builds, the history, the library): the view and its tab"),
          ("X", "close every tile of the tab that ended (Shift+x)")),
    _keys("Windows",
          ("Up, Down", "scroll what does not fit (PageUp, PageDown: ten lines)"),
          ("Left, Right", "the tab before, the next tab; a wide drawing: scroll it"),
          ("Enter, Delete", "on a step of a new pipeline (the menu Project, New pipeline): change it, remove it; "
                            "when you add one: Left, Right: the kinds of steps"),
          ("/", "in Builds: search by an ID, a role, the name of a board of the role, a variant, a command, a "
                "result, a tag or a pipeline; Enter: back to the list. Left, Right: current and the archive, the "
                "builds and the runs; Enter: what one holds, and its log (the last 500 lines). In the library (the "
                "menu Library): "
                "search its boards and modules by a name, a type, a role or a project; Left, Right: the other tab, "
                "Enter: where it is used"),
          ("Enter", "close it; on a device of the project: its parts and its wiring"),
          ("Esc", "close it"),
          ("Space", "Builds, the history and the library: on the box tab (always open in a new tab), from now on "
                    "they open in a tab of their own, not in a window (config.toml: [tui] views_in_tab); b, the "
                    "history and the library go to that tab again; from another window they are always a window")),
)
