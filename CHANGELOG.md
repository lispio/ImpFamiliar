# ImpFamiliar — changelog

*[Wersja polska](doc/CHANGELOG.pl.md)*

Notable changes of ImpFamiliar, newest first. Each heading is exactly the git tag of the release, `vX.Y.Z`;
`Unreleased` is what is done for the next one.
`v0.0.1` is the same code as `familiar/v0.0.1` in the Imp Lab repo, which keeps the history of its changes.

Categories: Added, Changed, Fixed, Removed, Security, Compatibility, Known limitations.

## v0.1.0 — 2026-12-31

The archive of the builds, with tags, flashing a kept build and the runs of the pipelines; commands and pipelines
changed or taken away, in the command line and in the TUI; the role and the tools of a command, the programmer of a
variant; the panel and the window Builds in the TUI, and its colour theme kept. Described in [getting
started](doc/getting-started.md).

### Added

- **A command or a pipeline changed or taken away:** `familiar command edit NAME` (`--group`, `--about`,
  `--interrupts`, `--role`, `-- COMMAND`; `""` takes a value away), `command remove`, `pipeline edit NAME --step ...`,
  `pipeline remove`. Only its lines change, with the comments of the others; first the lines that change, then a
  question (`--yes`, `--dry-run`). A pipeline that runs what goes is a warning. In the TUI: `e` and `Delete` in the
  panels Commands and Pipelines, Edit and Remove in their details and in the menu Project.
- **The role of a command:** `role = "nrf5340"` in a command, `familiar command create --role ROLE`, the field Role
  of New command in the TUI: on a board with another role it is a warning and a question, as for the role of a
  variant, which goes first. A step of a pipeline without `role`, and a build in the archive, take it too.
- **The tools of a board and of a command, the programmer of a variant:** `tools = ["west", "jlink"]` in a command with
  `board = true`, `programmer = "stlink"` in a variant, `familiar board tools NAME TOOL...` and `board add --tools`.
  A board without the tools of a command, or a variant flashed with none of them, is a warning and a question,
  never a refusal; `run --list` and `pipeline run --dry-run` say it too. In the TUI what does not fit the
  highlighted board is greyed with why, never hidden; Tools in the details of a board, and in Add a board.
- **The colour theme of the TUI is kept:** the one chosen with Theme in the palette (`Ctrl+P`) is the one it starts with
  the next time, `[tui] theme`. The palette and the themes come with Textual.
- **The archive of the builds:** a command with `archive_flash` (the files to flash) or `archive_info` (the files that
  say how it was built) keeps every build, whatever its result: the copies, `build.log` and `build.json`, in
  `~/.local/share/familiar/archive/`; in `current`, the last 25 of each role and variant. `familiar archive info`
  (the folders and their size), `familiar archive list` (the builds); `familiar config path archive FOLDER` /
  `--clear`. The command `build` of `examples/zephyr-boards` keeps its builds.
- **Flashing a kept build:** `familiar archive flash ID|latest COMMAND [VARIANT]`, with the board, `--save`,
  `--dry-run` and `--yes` as in `familiar run`. `{file}` in the steps of a command with `needs`: the file of `needs`,
  or with `archive flash` its copy in the archive. A build that did not end ok, or a copy whose SHA-256 is not the one
  kept, is a warning and you decide. Every build has an ID that never changes, `nrf52840-2026-12-28T14-02-11`: the
  name of its folder, shown by `archive list` with its tag; the history of the board has the ID of a build flashed.
  `archive info` shows the commands that flash from the archive, and where each command and the folder are written
  (`familiar.toml:94`). `examples/zephyr-boards`: `flash-esp-file`, `flash-jlink-file`, `flash-stlink-file`, which
  flash without west, with the key `device` in each variant and `[paths] openocd`.
- **Keeping a build for good:** `familiar archive add ID...` copies builds of current to the archive part, every file
  checked before the copy gets its name; `familiar archive remove ID... [--archived]` removes from current or from
  the archive, after a question, with a warning for a build that goes for good. `familiar archive list --archived`;
  the lists say whether the other part has a copy. `archive info` shows the archive part too; `archive flash ID`
  takes a build of the archive when current has none; a build that leaves current over the limit is said to be in
  the archive when it is.
- **Tags:** a build has a tag only when you give it one: `familiar run … --tag v0.1.0`, or later
  `familiar archive tag ID TAG` (`""` takes it away), in every copy of the build. A tag git would not take is a
  warning; a control character is refused. `--tag` in `archive list`, `archive add` and `archive flash latest`
  (the newest of the tag, in current or the archive). `[archive] keep = ["v?.?.?"]` in the project configuration:
  the builds ok of those tags go to the archive by themselves; `archive info` shows the patterns.
- **The runs of the pipelines in the archive:** every run is kept with `run.json` (the steps and how each ended), the
  builds of its steps and the log of every other step, in `pipelines/<pipeline>/run.NAME-TIME/` next to `builds/`;
  current keeps the last 25 runs of each pipeline. `familiar pipeline run --tag TAG` (the run and its builds) and
  `--auto-archive` (copied to the archive at its end, whatever the result). `familiar archive list --runs`;
  `archive add`, `remove` and `info` take runs; `archive list`, `flash` and `tag` find the builds of runs;
  `pipeline history` shows the ID of the run.
- **The space of the archive:** `familiar archive info` says the free space on the disk of the archive (`free` in
  JSON); a copy to the archive larger than it is a warning, and you decide.
- **A build kept for a board:** `familiar run COMMAND VARIANT --for BOARD` keeps the build of a command that works on
  no board for a board of your collection; a role of the build the board does not have is a warning, and
  `--dry-run` names the board (`for`). The history of the board has the builds kept for it (`built`) and those kept by
  a run on it (`kept`); `familiar board history` shows them: `build xiao for the board, kept ID`.

In the TUI:

- The panel Builds under Boards, with the builds of current: All, Single (outside the pipelines) and Pipelines (of
  their runs), `B` or a click on the title; Single and Pipelines show those of the highlighted board of your
  collection.
- The window Builds (`b`, the menu Project): the builds and the runs of current and of the archive, a tab each, with a
  search and only failed; Enter shows what one holds and the end of its log. A line under the search says what
  current and the archive take, how many builds and runs each has, and the free space on the disk.
- In the panel and in the window: Space marks, `a` copies to the archive, `Delete` removes (in current, Copy to the
  archive first when one is not there), `t` changes the tag of a build, `f` flashes it on the highlighted board.
- `r` on a command that keeps its build, with a board of your collection highlighted, keeps it for that board, as
  `--for`.
- `R` on a command that keeps its build has the field tag; `R` on a pipeline: the tag of the run and auto-archive.
- The menu View, Outputs in tabs, or in Main: a new output in a tab for each command and variant, while you stay
  where you are (`[tui] outputs`).
- Builds, the history and the library in a tab of their own: the box tab (always open in a new tab) on top of their
  window (`[tui] views_in_tab`); `x` or Esc closes the tab.

### Changed

- The steps of a pipeline write through a pipe, to the log of the run: some programs drop their colours, and one that
  asks something gets no answer.
- `q` in the TUI also asks while a tile is open, or a view in a tab: what they show goes when familiar closes.
- `R` on a pipeline in the TUI opens its options, no longer only a message.
- JSON, new fields: `role` (`run --list`), `kept` (`pipeline history`), `tag` and `auto_archive`
  (`pipeline run --dry-run`), `for` (`run --dry-run`), `kept` and the event `built` (`board history`). The fields that
  were there stay as they were.

### Fixed

- The field of what a command does is shown again in New command and Edit the command of the TUI, and Tab gets
  there. Since v0.0.4 it was hidden, so what a command does could not be written there.
- A build for a role on a board without a role: familiar now says so before the question ("The build hello_world is
  for sample, this board has no role."). Before, it asked only what the command does, without this line.

### Compatibility

- familiar 0.0.4 refuses a command with `archive_flash`, `archive_info`, `role` or `tools`, or with `{file}`, a
  `familiar.toml` with `[archive]`, a user configuration with `[archive]` or with `theme`, `outputs` or `views_in_tab`
  in `[tui]`, and a `boards.toml` with the tools of a board. The files of 0.0.4 work as they are, with one exception:
  a path in `[paths]` can no longer be named `file`.
- familiar 0.0.4 takes `programmer` in a variant as one more value of it, and says nothing about the tools.

### Known limitations

- Only in the command line: `board identify` of a board that is in the collection, `--baud`, `--json` and `--yes`.
- In a tab of their own only Builds, the history and the library; the other windows open over the panels.
- A new name of a command or a pipeline, and a command with several steps or a shell: in the file, by hand.
- Not checked on real hardware: a USB-UART adapter linked with a board, and a board with a USB-serial chip without a
  serial number (e.g. CH340).

## v0.0.4 — 2026-12-21

Pipelines, the card of a project, the library, the histories, and a monitor that waits for its board; boards of other
makers, with several ports or none; commands added without writing the file; the TUI now does almost everything the
command line does. Described in [getting started](doc/getting-started.md).

### Added

- **Boards with several ports, with two cables, or without a serial port:** each is one board. `familiar board port`
  (the port of the monitor, your names for the ports), `board link` and `board unlink` (a second cable, a USB-UART
  adapter), `--port 04` or `--port logs`; `monitor_port` and `serial_port` in a board type.
- **`{probe}` in a command:** the USB serial number of the board, so J-Link and ST-LINK take the right one of several.
  familiar shows `{probe}`, not the number.
- **`familiar command create NAME -- COMMAND`:** a new command at the end of `familiar.toml`; the rest stays as it is.
- The example `examples/zephyr-boards`: five boards of three makers in one project ([tested
  boards](doc/tested-boards.md)).
- A warning before a command that does not say which board it works on, when another one of the same USB maker is
  connected.
- **Pipelines:** commands, scripts and the monitor one after another, under one name, in a file of their own
  (`pipelines.toml`, named in `[project]`). `familiar pipeline list`, `pipeline run NAME` (it asks once, before the
  first step), `pipeline create NAME --step STEP`, `pipeline history`. A step works on every connected board with its
  role; `parallel`, `delay`, `duration`, `{saved}`, and a pipeline run by another one.
- **`familiar config init [FOLDER]`:** a new `familiar.toml` with one command that works and examples of the rest. A
  file that is there is never changed.
- **The card of the project:** `familiar project [DEVICE]`, `--notes`; `name`, `help` and `notes` in `[project]`,
  `[[docs]]`, `[[devices]]` with their parts and wiring drawings.
- **The library:** `familiar library [NAME]`: your boards and the modules of all your projects, and where each is used.
- **The history of the boards:** `familiar board history [NAME]`; `familiar board list` shows the last run of each
  board.
- **The monitor waits for its board:** `familiar board monitor --reconnect [TIME]`; `[monitor] reconnect` in the user
  configuration is the longest wait. A gap is marked in the saved file.
- Several folders of scripts: every path whose name starts with `scripts_`; `familiar script run FOLDER/NAME`.
- Your own folders for the saved outputs and the histories: `[save] folder` and `[history] folder` in the user
  configuration; `familiar config path save|history FOLDER` / `--clear`.
- The documentation as a site, with a description of the code (the extra `[docs]`).
- The example `examples/zephyr-samples`: the card of the project, notes and a pipeline.

In the TUI:

- A new bar at the top: one menu (`F2`), tabs, and the state: the profile, the project, how many boards are connected
  and how many actions run.
- The panels Scripts and Pipelines (`c`), next to Commands; New pipeline in the menu Project.
- Runs and monitors with options (`R`, `o`): the arguments after `--`, `--save`, `--duration`, a restart first.
- Tiles in tabs: `0` to `9` show a tab, `t` moves a tile, `z` zooms it, `X` closes the ones that ended. A pipeline has a
  tab of its own.
- The project, the library, the histories (`h`), the outputs to remove, the paths, the check of the configuration, the
  doctor; Create a configuration, Create a profile; Rename in the details of a board.
- New command: the command pasted as it works in the terminal, in the menu Project and in the details of a board.
- The ports of a board as rows (`▸`, Right, Left); Ports and Link with a board in its details.
- Adding a board that does not present itself, with its identifier; Read id reads it, after your yes.

### Changed

- **The key `v` in the TUI is gone:** the outputs are always tiles.
- A monitor in the TUI is no longer stopped by another action on its board: it gives up the port and goes on after it. A
  monitor in another terminal is still stopped, after your yes.
- The programs the TUI runs get no input: run a script that asks something in a terminal.
- After the start of the TUI the panel Commands has the focus.
- `familiar config check` shows the file of the pipelines and the folders `save` and `history`; `familiar config trust`
  asks about the file of the pipelines too.
- A board with several ports is one entry in `board list` (also with `--json`), not one for each port. When none of them
  is set for the monitor, familiar asks which one.
- The panel Boards has other columns: name, role, port, last run, note, type.
- JSON, new fields: `ports`, `links`, `main_connected`, `last_run` and `last_used` (`board list`), `monitor_port` and
  `serial_port` (`board types`), `args` (`run --list`), `folder` and `path`
  (`script list`), `pipelines_config`, `pipelines_trusted` and `user_paths` (`config check`), `pipelines_file`
  (`config trust`). The fields that were there stay as they were.

### Fixed

- A stop (`s`, Ctrl+C, `--duration`) also ends the programs a program has started (`west` starts `esptool`). They used
  to go on and keep the port of the board.
- A program that cannot be started (no right to run it, a script without `#!`) gives a message, not a traceback.
- A damaged file of the trust means that familiar asks again, not a traceback.
- `board rename` and `board remove` change nothing when the file of a profile is damaged. Before, the board had its new
  name, and some of its roles the old one.
- An emoji in what a role means, or in a path, no longer damages the file of the profile.
- Two saves of the same command in one second: the second gets `-2` at the end of its name, not an error.
- In the TUI: a damaged file of a profile no longer ends it; a double click in a window no longer does a thing twice or
  ends it with an error; a text in `[ ]` (a note, an argument) is shown as it is; a rare error while it closes.

### Compatibility

- familiar 0.0.3 refuses a `familiar.toml` with the new keys of `[project]` (`name`, `help`, `notes`, `pipelines`), with
  `[[docs]]` or with `[[devices]]`, and a user configuration with `[save] folder`, `[history]` or `[monitor]`. The files
  of 0.0.3 work as they are, with one exception: a path in `[paths]` can no longer be named `probe`.
- familiar 0.0.3 also refuses a command with `{probe}`, a board type with `monitor_port` or `serial_port`, and a
  `boards.toml` in which a port was set or a device linked.

### Known limitations

- Only in the command line: `board identify` of a board that is in the collection, `--baud`, `--json` and `--yes`.
- `familiar command create` and `familiar pipeline create` only add; what is in the file is changed by hand.
- Not checked on real hardware: a USB-UART adapter linked with a board, and a board with a USB-serial chip without a
  serial number (e.g. CH340).
- `familiar --version` of this release prints `familiar 0.0.3`.

## v0.0.3 — 2026-12-10

Roles of your own, with what they mean, and extra roles of a board, in the command line and in the TUI; Twister
in the example. Described in [getting started](doc/getting-started.md).

| What | Version |
|---|---|
| ImpFamiliar | 0.0.3 |
| Configuration format | `v1` (`[familiar] format = "v1"`) |
| Python | 3.12 or newer |
| System | Linux |
| TUI | Textual 8.2 or newer, below 9 (the extra `[tui]`) |
| Tested boards | [list](doc/tested-boards.md) |

### Added

- Extra roles of a board: `familiar board role NAME --add-extra ROLE` / `--remove-extra ROLE`, `[extra_roles]` in
  the profile. A board is chosen by its role; `--role ROLE --extra` (in `run` and `board monitor`) takes a board
  with it as an extra role too. No warning when the build is for an extra role of the board.
- Your own roles in the profile, with what they mean: `familiar role list`, `role add NAME ["HELP"]`,
  `role help NAME ["HELP"]`, `role remove NAME` (`[defined_roles]`). The roles a board may have: those of the
  project and those of the profile.
- `familiar doctor` warns about a role of a board that is not defined.
- In the TUI: the menu Roles (Show the roles, Add a role, What a role means, Remove a role); Extra roles in the
  details of a board; `+ new role` in Set role and Add board.
- The example `examples/zephyr-samples`: the command `twister` (on native_sim): one scenario, several, or the
  failed ones again (`-- --only-failed`); the role `spare`.
- In getting started: the table "The command line and the TUI": what each of them does.

### Changed

- The texts say "role" and "extra roles", as the keys `role` and `extra_roles`.
- A role not defined: `no role 'x' (roles: ...); add it: familiar role add x` (was `no role 'x' in familiar.toml`).
- `familiar board list` shows the extra roles: `role node +nexus`; its JSON rows have `extra_roles`, and so does
  the result of `board role`.
- In the TUI: the details of a board show `role:` and `extra roles:`, without what they mean (that is in the menu
  Roles); Set role and Add board choose from the list only (any name: in the command line, when no role is
  defined).

### Fixed

- The TUI no longer fails when it closes while the boards are read again.

### Compatibility

- familiar 0.0.2 refuses a profile with `[extra_roles]` or `[defined_roles]`: unknown tables for it. A profile
  without them works with both.

### Known limitations

- The TUI does not do everything the command line does: see the table "The command line and the TUI" in
  [getting started](doc/getting-started.md#the-command-line-and-the-tui).
- Boards of other makers (e.g. Nordic, STM32) are not checked: a board with several serial ports, or with none, is
  not handled as one board.

## v0.0.2 — 2026-12-09

The first TUI, over the same core as the command line, and the small additions it needed: groups of commands,
notes on boards, the folders of a profile. Described in [getting started](doc/getting-started.md).

| What | Version |
|---|---|
| ImpFamiliar | 0.0.2 |
| Configuration format | `v1` (`[familiar] format = "v1"`) |
| Python | 3.12 or newer |
| System | Linux |
| TUI | Textual 8.2 or newer, below 9 (the extra `[tui]`) |
| Tested boards | [list](doc/tested-boards.md) |

### Added

- The TUI (`familiar tui`, the extra `[tui]` with Textual): the boards in sections (connected, busy, unknown, not
  connected), the commands in their groups and their variants with what is built, in one window, with the mouse or
  the keyboard. Runs, dry runs and monitors in tabs, or in tiles in two columns; several at once, not the same one
  twice. The same questions and warnings as the command line, as dialogs, one at a time, each with the action that
  asks. Before an action on a board whose monitor runs in the TUI: a warning, and the monitor is stopped after a
  yes.
- In the TUI: the details of a board (the identifier hidden until Show id), Add board with a role, Set role, Edit
  note, Remove; the details of a command (its steps and where its paths are); Switch profile for that window only;
  Set a folder in `[paths]` of the profile; Trust the configuration.
- `[familiar] mode = "tui"`: a bare `familiar` opens the TUI; `familiar cli` shows the help of the command line.
- `[tui] boards_refresh` (default `2s`): how often the TUI reads the boards again.
- `familiar board note NAME "NOTE"` / `--clear`: your note on a board, in `boards.toml`, never in the log.
- `familiar board list` says which programs use the port (`in use by picocom`) and shows the note.
- `group` of a command: `familiar run` and the TUI list the commands in their groups.
- `familiar profile path NAME FOLDER` / `--clear`: a folder in `[paths]` of the profile; `familiar profile show`
  lists them.
- The example `examples/zephyr-samples`: the commands `talk` and `long` (no board, no build) and groups.

### Changed

- JSON: `familiar run --list` rows have `group`, `board` and `paths` (where each path is, which place gives it,
  whether it is there); `familiar board list` rows have `in_use` and `note`; `familiar profile show` has `paths`.
  The fields that were there stay as they were.

### Compatibility

- familiar 0.0.1 refuses a `boards.toml` with a note, and a project configuration with `group`: unknown keys for
  it. A profile with `[paths]` works with both.

### Known limitations

- The TUI does not do yet, in the command line: `board rename`, `board identify`, adding a board that does not
  present itself, `output`, `script`, `config check`, `doctor`, and `--save`, `--duration`, `--yes` and the
  arguments after `--` of a run.
- The TUI is partly checked on real boards: two XIAO ESP32-C6 at once ([tested boards](doc/tested-boards.md)).

## v0.0.1 — 2026-12-09

The first release: the command-line interface (CLI) with all its basic functions. Released together with Imp Nexus
`nexus/v0.1.1`.

| What | Version |
|---|---|
| ImpFamiliar | 0.0.1 |
| Configuration format | `v1` (`[familiar] format = "v1"`) |
| Python | 3.12 or newer |
| System | Linux |
| Tested boards | [list](doc/tested-boards.md) |

### Added

- Profiles: one set of configuration per project, chosen by `--profile`, `FAMILIAR_PROFILE`, the project folder or
  the default; a log for each profile, without secrets and, without `--debug`, without identifiers.
- Configuration files in TOML with a format number, checked with the file and the line; `familiar config check`.
- Trust in a project configuration (SHA-256 per profile): its commands run only after a yes, or `--yes`.
- `familiar run`: the commands of a project, with variants, steps, values in the arguments, no shell unless asked
  for, arguments after `--`, `--dry-run`, `--save` (every line with the time), `--duration`.
- Paths (`[paths]`): builds, scripts, logs and any other folder, from the project, the profile or `--path`.
- Builds: `output` and `needs`, `familiar run COMMAND --list` / `--built`, `familiar output list` and
  `familiar output remove`, which removes only folders inside workdir or the builds folder.
- `familiar script list` and `familiar script run`: the scripts of a project.
- Boards: board types, your collection (by USB serial or by asking), roles per profile, `familiar board list`,
  `add`, `rename`, `remove`, `role`, `types`, `identify`; choosing a board by name, role or port.
- Commands on a board: `{port}`, `{board}`, `{role}`; an action that interrupts a board says what happens, asks and
  is logged as a user action; a port used by another program is refused.
- `familiar board monitor`: any board, read only, without a restart; `--reset` restarts it on purpose, after a yes.
- `familiar doctor`: Python, configuration, trust, programs, paths, access to the ports and boards; it changes
  nothing and runs no program.
- Exit codes that stay the same, and `--json` for the results (lists, checks, dry runs).

### Known limitations

- Linux only.
- Python 3.11 is not checked yet: until it is, the minimum is 3.12 (in Imp Lab, `familiar/v0.0.1`
  gave 3.11).
- Only the CLI; the TUI comes in a later version.
- Boards checked on real hardware: see the [list of tested boards](doc/tested-boards.md). The XIAO ESP32-C6 is
  partly tested: the rare paths (`flash-erase`, `board identify`, a port used by another program, a board unplugged
  during the monitor, `doctor` without access to the port) are not checked on the board yet.
