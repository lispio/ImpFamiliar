# ImpFamiliar — getting started

*[Wersja polska](getting-started.pl.md)*

This guide describes ImpFamiliar as it is now: the command line (CLI) and the TUI, a window over the same
functions; profiles, configuration files, the commands and scripts of a project, boards and the log of each
profile. It grows with every new command.

## Contents

1. [Quick start](#1-quick-start)
2. [Install](#2-install)
3. [How a run works](#3-how-a-run-works)
4. [Global options](#4-global-options)
5. [Commands](#5-commands)
6. [Profiles](#6-profiles)
7. [Configuration files](#7-configuration-files)
8. [Running commands](#8-running-commands)
9. [Boards](#9-boards)
10. [The TUI](#10-the-tui)
11. [The log of a profile](#11-the-log-of-a-profile)
12. [Exit codes and JSON output](#12-exit-codes-and-json-output)
13. [Common problems](#13-common-problems)
14. [Tests](#14-tests)
15. [The documentation site](#15-the-documentation-site)

## 1. Quick start

Linux, Python 3.12+, inside a virtual environment:

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[tui]"
familiar config check
```

The first run makes the profile `default` and shows which files it uses:

```text
profile:        default (chosen by default)
profile file:   /home/you/.config/familiar/profiles/default.toml
user config:    none, defaults used
mode:           cli (a bare familiar opens it)
project config: none found (familiar.toml here or above, or --config FILE)
save folder:    /home/you/.local/share/familiar (from default)
history folder: /home/you/.local/share/familiar (from default)
configuration OK
```

**1. A profile for your project**, chosen by itself whenever you work in its folder:

```sh
familiar profile create lab --project ~/src/my-project
cd ~/src/my-project
```

**2. A configuration of the project**, the file `familiar.toml` in its folder. When the project has one already, leave
this step out: familiar never writes over it.

```sh
familiar config init
#  created: /home/you/src/my-project/familiar.toml
#  it has one command: familiar run hello
#  the rest are examples: open the file and read on
```

**3. The first command:**

```sh
familiar run                 # the list of commands
familiar run hello --dry-run # what would run
familiar run hello           # the first time: shows the commands and asks whether to trust the file
```

**4. Your own commands.** In `familiar.toml` take away the `#` before an example, or write a command of your own:

```toml
[[commands]]
name = "test"
help = "run the tests"
run = ["make", "test"]
```

After every change of the file familiar asks again whether you trust it. All the keys:
[running commands](#8-running-commands).

**5. The same in a window**, with the mouse or the keyboard ([the TUI](#10-the-tui)):

```sh
familiar tui
```

## 2. Install

- **Python 3.12+** (the configuration is read with `tomllib`, part of Python since 3.11).
- **One package:** `pyserial` (serial ports; installed with familiar).
- **For the TUI only:** the extra `[tui]`, which installs [Textual](https://textual.textualize.io/) (MIT) and what
  it needs: `rich`, `Pygments`, `markdown-it-py`, `mdit-py-plugins`, `linkify-it-py`, `mdurl`, `platformdirs`,
  `typing_extensions`. The command line works without it.
- **A virtual environment.** On Ubuntu 24.04 `pip` outside a virtual environment is refused by the system. In a
  Zephyr workspace use its environment (e.g. `~/src/.venv`), where `west` lives too.

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[dev]"        # [dev]: also pytest and pytest-cov for the tests
pip install -e "ImpFamiliar[dev,tui]"    # [tui]: also the TUI
```

`-e` (editable): changes in the code work at once, without installing again. The command `familiar` is there while
the environment is active (`source ~/src/.venv/bin/activate`), or as `~/src/.venv/bin/familiar`.
`python -m familiar` works too.

Only to use familiar, without working on its code: `pipx install git+https://github.com/lispio/ImpFamiliar@v0.0.3`
(pipx makes its own environment); for the TUI then `pipx inject imp-familiar "textual>=8.2,<9"`.

## 3. How a run works

Every run of `familiar`:

1. reads the user configuration `~/.config/familiar/config.toml`, if there is one;
2. makes the profile `default` if it does not exist yet;
3. chooses the profile ([profiles](#6-profiles));
4. finds and checks the project configuration ([configuration files](#7-configuration-files));
5. opens the log of the profile ([the log](#11-the-log-of-a-profile)) and runs the command.

A bare `familiar`, without a command, shows the help, or opens the TUI when the user configuration says
`[familiar] mode = "tui"` ([configuration files](#7-configuration-files)).

Every configuration file the run uses is checked before the command runs. An error in one stops the run with exit
code 3 ([exit codes](#12-exit-codes-and-json-output)).

## 4. Global options

They go **before** the command: `familiar --profile lab config check`, not `familiar config check --profile lab`.

| Option | What it does |
|---|---|
| `--help`, `-h` | Help. Also after a command or a group: `familiar profile --help`, `familiar profile create -h`. |
| `--version` | Prints `familiar 0.0.3`. |
| `--profile NAME` | Uses this profile for this run only. The profile must exist. |
| `--config FILE` | The project configuration file for this run, with any name. It must exist and be a valid configuration. |
| `--path NAME=DIR` | A path for this run only, over the project and the profile, e.g. `--path logs=/media/card` ([paths](#paths)). `DIR` is relative to the current folder. May be given several times. |
| `--json` | Prints the result as JSON instead of text ([JSON](#12-exit-codes-and-json-output)). |
| `--debug` | Also writes identifiers to the log: paths, serial numbers and MAC addresses. Prints a warning. Do not share such a log publicly as it is. |

## 5. Commands

### `familiar tui`, `familiar cli`

`familiar tui` opens the TUI ([the TUI](#10-the-tui)); it needs the extra `[tui]`. With `[familiar] mode = "tui"`
a bare `familiar` opens it too, and `familiar cli` shows the help of the command line. A command given, e.g.
`familiar board list`, always runs in the command line.

### `familiar profile list`

Lists the profiles. `*` marks the one this run uses; a profile with a project folder shows it.

```text
* default
  lab  (project: /home/you/src/my-project)
```

### `familiar profile create NAME [--project DIR] [--project-config FILE]`

Creates a profile.

| Parameter | Meaning |
|---|---|
| `NAME` | The name: letters, digits, `-` and `_` only. It must not exist yet. |
| `--project DIR` | The project folder. In it and in every folder below it, this profile is chosen by itself. The folder must exist. |
| `--project-config FILE` | The project configuration file, used in every run with this profile, wherever you are. Without it, familiar looks for `familiar.toml` in the current folder and the folders above it ([which file](#the-project-configuration)). It is checked when the profile is made. |

Paths are stored as absolute paths. The profile file is readable only by you.

### `familiar profile show [NAME]`

Shows one profile: its file, project folder and configuration file, and the folders of its `[paths]`. Without
`NAME`: the profile this run uses.

### `familiar profile path NAME [FOLDER] [--clear]`

Puts a folder in `[paths]` of the profile of this run, over the one of the project ([paths](#paths)), e.g. your
own scripts:

```sh
familiar profile path scripts ~/dev/scripts
#  profile default: scripts = /home/you/dev/scripts
familiar profile path scripts --clear
#  profile default has no path scripts
```

The folder must be there; it is stored as an absolute path. The name follows the rules of [paths](#paths). The
log gets the name (`profile path set: scripts`), the folder only with `--debug`. In the TUI:
Settings → Paths.

### `familiar config check`

Checks every configuration file this run uses and shows which ones they are, whether you trust those of the project
([trust](#trust)), and every folder with where it was set ([paths](#paths)):

```text
profile:        lab (chosen by project folder)
profile file:   /home/you/.config/familiar/profiles/lab.toml
user config:    none, defaults used
mode:           cli (a bare familiar opens it)
project config: /home/you/src/my-project/familiar.toml
trusted:        yes
path builds:   /home/you/src/my-project/build (from default)
path scripts:  /home/you/src/my-project/scripts (from project)
path logs:     /media/card (from --path)
save folder:    /home/you/.local/share/familiar (from default)
history folder: /home/you/.local/share/familiar (from default)
configuration OK
```

Exit code 0: all valid. In the TUI: Settings → Check the configuration.

### `familiar config path save|history|archive [FOLDER] [--clear]`

Where the outputs saved without a file name go (`save`), where the histories of the boards and of the pipelines are
(`history`), or where the builds are kept (`archive`, [the archive](#keeping-the-builds-the-archive)). It is for every
profile, so it is kept in the user configuration
([config.toml](#the-user-configuration-configfamiliarconfigtoml)):

```sh
familiar config path save ~/logs/familiar
#  save folder: /home/you/logs/familiar (from user config), for every profile
familiar config path save --clear
#  save folder: /home/you/.local/share/familiar (from default), for every profile
```

- The folder must be there. The change works from the next run.
- Only one line of `config.toml` changes; the rest, your comments too, stays. A line written in an unusual way is not
  changed: familiar says what to write there yourself.
- No file is moved. After a change of `history` the history until now stays in its old folder and is not shown any
  more; familiar says which files these are. To go on with it, move them to the new folder.

In the TUI: Settings → Paths; the TUI uses the new folder at once.

### `familiar config init [FOLDER]`

Makes a new `familiar.toml` in `FOLDER` (without it: in the current folder). It has one command that works, `hello`, and
commented examples of the rest: commands with variants, boards, devices, pipelines.

- A file that is there is never changed: `... is there already: nothing was changed` (exit code 2).
- When the profile has a `config` of its own, it goes on using that file, not the new one. familiar warns, and shows the
  command that makes a profile for the new one ([which file](#the-project-configuration)).

In the TUI: Project → Create a configuration.

### `familiar config trust [--yes]`

Shows every command of the project configuration and asks whether to trust the file ([trust](#trust)); then the same for
the file of its [pipelines](#pipelines), when there is one. `--yes`: trust without asking, for scripts.

### `familiar doctor`

Checks that the environment of the profile is ready, and says what is missing and how to fix it. It only reads:
it installs nothing, changes nothing and runs no program, so it needs no trust.

| Check | What |
|---|---|
| Python | The version of Python, and whether `pyserial` is installed. |
| Configuration | The files of this run (as `familiar config check`), and whether you trust the project configuration ([trust](#trust)). |
| Programs | The first argument of every step of the commands, and of `read_id` and `reset` of the board types: in `PATH`, or, for a path, an executable file. Commands with `shell = true` are not checked: their programs cannot be told from the shell text. |
| Paths | Every path of the project ([paths](#paths)) exists and is a folder. |
| Ports | The connected serial ports can be read and written; if not, the group to join (e.g. `dialout`). |
| Boards | Connected ports without a board type, boards of the collection with an unknown type, and, when the project lists roles, connected boards without a role. |

```text
ok       python 3.12.3, pyserial 3.5
warning  familiar.toml is not trusted: its commands ask first; read its commands and trust it: familiar config trust
problem  program not found in PATH: codechecker (used by command 'analyze'); install it, or activate the virtual environment it is in
info     path builds: /home/you/src/build does not exist yet (the first build makes it)
warning  path scripts: /home/you/src/my-project/scripts does not exist: familiar script does not work; make it, or give another folder for scripts (the profile, or --path)
ok       serial ports: 1 accessible
3 to look at: 1 problem(s), 2 warning(s)
```

- **ok**: fine; **info**: nothing to do; **warning**: worth fixing, the work goes on (e.g. a missing scripts
  folder: scripts are optional); **problem**: something will not work.
- Exit code 1 when there is a problem; warnings alone give 0.
- An invalid configuration file stops the run before the doctor, as for every command (exit code 3, with the file
  and the line); an invalid board types file or collection is a problem in the list.
- The log gets only the summary (`doctor: 1 problem(s), 2 warning(s)`); with `--debug` also each message.

### `familiar project [DEVICE]`, `familiar project --notes`

The card of the project: what it is, its devices and parts, documents and notes ([the card](#the-card-of-the-project)).
It only reads.

| Command | What it shows |
|---|---|
| `project` | The whole card: the name, the folders, how many commands and variants, the devices in their groups, the parts and the devices they are in, the documents. |
| `project DEVICE` | One device: its board, parts, document, and the drawing of its connections. |
| `project --notes` | The notes of the project, the first 100 lines. |

In the TUI: Project → Show the project.

### `familiar library [NAME]`

Your boards and the modules of all your projects, and where each of them is used ([the library](#the-library)). `NAME`:
one board or one module. It only reads. In the TUI: the menu Library.

### `familiar run [COMMAND] [VARIANT] [options]`

Runs a command of the project configuration ([running commands](#8-running-commands)). Without `COMMAND`: the
list of commands, in their groups when they have one ([groups](#groups)).

| Parameter | Meaning |
|---|---|
| `COMMAND` | The command, by its `name` in the project configuration. |
| `VARIANT` | The variant, for a command that needs one, e.g. `familiar run build nexus-web`. For a command with `needs`, it may be left out when one variant is ready; with several, familiar asks ([builds](#builds-and-other-outputs)). |
| `--list` | The list of commands; with `COMMAND`: the list of its variants, for a command with `output` also which are built (time, size). A variant whose build the command does not flash says why: `(stlink: not with west, jlink)` ([tools](#which-commands-fit-a-board-tools)). In JSON: `tools` of a command, `programmer` and `fits` of a variant. |
| `--built` | Only the variants of `COMMAND` that are built, e.g. `familiar run build --built`. |
| `--dry-run` | Shows the steps with every value filled in and the folder they run in; runs nothing. |
| `--tag TAG` | The tag of the build, for a command that keeps it ([tags](#tags)), e.g. `--tag v0.1.0`; without it the build has none. |
| `--for BOARD` | For a command that keeps its build and works on no board: the board of your collection the build is for. It goes to the history of the board, and to the panel Builds of the TUI; a role of the build the board does not have is a warning. |
| `--save [FILE]` | Also saves the output, every line with the time of the computer ([saving](#saving-the-output)). |
| `--duration TIME` | Stops the command after this time: `30s`, `15m`, `2h`, `2d`. |
| `--board NAME`, `--role ROLE [--extra]`, `--port PORT` | For a command that works on a board: which board ([choosing a board](#choosing-a-board)). |
| `--yes` | Answers yes without asking, for scripts: trusts a new or changed configuration, and accepts what the command does to a board. |
| `-- ARGS` | At the very end: arguments for a command with `args = true`, e.g. `familiar run check-card -- /media/card` ([arguments](#arguments-after---)). |

Options with a value go after `COMMAND` and `VARIANT`: `familiar run monitor --save`, not
`familiar run --save monitor` (there `monitor` would be the file name).

### `familiar command create NAME [options] -- COMMAND`

Adds a command to the project configuration, at its end; what is there stays as it is
([adding a command](#adding-a-command)).

| Option | What it does |
|---|---|
| `--group GROUP` | The group it is listed in. |
| `--about HELP` | One line for the list of commands. |
| `--interrupts TEXT` | For a command that stops what runs on the board, e.g. a flash: what happens to it; shown, and asked before each run. |
| `--role ROLE` | The role of the board it is for: on a board with another role it is a warning and a question before it runs ([another role](#commands-on-a-board)). A project with `[[roles]]` takes only one of them. |
| `--dry-run` | Checks it and shows what would be written; writes nothing. |

### `familiar command edit NAME [options] [-- COMMAND]`, `familiar command remove NAME`

Changes a command of the project configuration, or takes it out ([changing a command](#changing-or-removing-a-command)).

| Option | What it does |
|---|---|
| `--group GROUP`, `--about HELP`, `--interrupts TEXT`, `--role ROLE` | As in `command create`: takes the place of what is written; `""` takes it away. |
| `-- COMMAND` | What it runs, as in the terminal; only for a command with one `run`, without a shell. |
| `--dry-run` | Checks it and shows the lines that would change; writes nothing. |
| `--yes` | Writes it without the question (for scripts). |

`command remove` takes `--dry-run` and `--yes` too.

### `familiar script list`, `familiar script run NAME [options] [-- ARGS]`

The scripts of the project, in the folders of the paths `scripts` and `scripts_...` ([scripts](#scripts)).

| Command | What it does |
|---|---|
| `script list` | The scripts, each with the first line of its description; with several folders, under the name of each. |
| `script run NAME [-- ARGS]` | Runs one script with these arguments, e.g. `familiar script run check-card -- /media/card`. `NAME`: the file name, or without its suffix (`check-card` for `check-card.py`); `FOLDER/NAME` when two folders have it. |

`script run` takes `--dry-run`, `--save [FILE]` and `--duration TIME`, as `familiar run`.

### `familiar pipeline ...`

The pipelines of the project: its commands, scripts and the monitor, one after another, under one name
([pipelines](#pipelines)).

| Command | What it does |
|---|---|
| `pipeline list` | The pipelines: what each does, its steps, and how it ended last. |
| `pipeline run NAME [--tag TAG] [--auto-archive] [--dry-run] [--yes]` | Runs the steps one after another, to the first that fails. Asks once, before the first step. Every run is kept in the archive ([the runs of a pipeline](#the-runs-of-a-pipeline-in-the-archive)); `--tag`: the tag of the run and of its builds; `--auto-archive`: the run is copied to the archive at its end. `--dry-run`: shows what would run and on which boards, runs nothing; exit code 1 when the pipeline would not start. |
| `pipeline create NAME --step STEP ... [--about HELP] [--dry-run] [--yes]` | Adds a pipeline to the file of the pipelines. `--step`, once for each step: the step as it is written in the file, in single quotes. `--dry-run`: checks it and shows what would be written. |
| `pipeline edit NAME [--step STEP ...] [--about HELP] [--dry-run] [--yes]` | Changes a pipeline: `--step`, once for each step, takes the place of all its steps; `--about ""` takes what it does away. Shows the lines that change and asks; the rest of the file stays as it is. |
| `pipeline remove NAME [--dry-run] [--yes]` | Takes a pipeline out of the file, after a question; another pipeline that runs it is a warning. Its history and its runs in the archive stay. |
| `pipeline history [NAME] [--last N] [--all]` | When the pipelines of this project ran and how they ended, the newest first. `--last N`: how many (default 20). `--all`: of every project. |

### `familiar output list [COMMAND]`, `familiar output remove ...`

The folders the commands of the project make, e.g. builds ([builds](#builds-and-other-outputs)).

| Command | What it does |
|---|---|
| `output list [COMMAND]` | The outputs that exist: command, variant, folder, size, time of the last change. |
| `output remove COMMAND VARIANT...` | Removes the outputs of these variants, e.g. `familiar output remove build nexus-web il-th1`. |
| `output remove COMMAND [--all]` | All the outputs of a command (`--all` is needed when it has variants). |
| `output remove --all` | The outputs of every command. |

`output remove` shows what goes and asks first; `--yes` for scripts, `--dry-run` shows and removes nothing.

### `familiar archive info`, `list`, `add`, `remove`, `tag`, `flash`

The builds kept by the commands with `archive_flash` or `archive_info`, and the runs of the pipelines ([the
archive](#keeping-the-builds-the-archive), [the runs of a pipeline](#the-runs-of-a-pipeline-in-the-archive)).

| Command | What it does |
|---|---|
| `archive info` | The folder of the archive and where it comes from, the free space on its disk (in GiB; `free` in JSON, in bytes), the folders of the project, of current and of the archive with their size, the limit of current, the commands that keep their builds with their files, the commands that flash from the archive, the patterns of `[archive] keep`; each command, the patterns, and the folder when you set it, with the file and line it is written in (`familiar.toml:88`); the builds in current and in the archive by role and variant, and the runs of each pipeline. |
| `archive list [--archived] [--tag TAG] [--runs]` | The builds in current, or in the archive, by role and variant, the newest first: ID, command, result, tag, size, whether the other has a copy, and the run of a build of a run; `--tag`: only the builds of that tag; `--runs`: the runs of the pipelines, by pipeline. |
| `archive add ID...\|--tag TAG [--dry-run] [--yes]` | Copy builds or runs of current to the archive, where they stay until you remove them ([keeping a build for good](#keeping-a-build-for-good)); `--tag`: every build and run of current of that tag; `--dry-run`: shows what would be copied, copies nothing; `--yes`: says yes to the warning of a copy in current that is not the file kept. |
| `archive remove ID... [--archived] [--dry-run] [--yes]` | Remove builds or runs from current, or from the archive; a copy in the other stays. Asks first; `--yes`: without asking, the warnings are shown all the same; `--dry-run`: shows what would go, removes nothing. |
| `archive tag ID TAG [--dry-run]` | Give a build a tag, or with `""` take it away; every copy of it gets it ([tags](#tags)). `--dry-run`: shows the change, changes nothing. |
| `archive flash ID\|latest COMMAND [VARIANT] [--tag TAG] [options]` | Flash a build of current or of the archive with a command that has `needs` and `{file}` ([flashing a kept build](#flashing-a-kept-build)); `VARIANT`: only a build of this variant, needed when several fit; `latest --tag`: the newest of that tag, in current or in the archive. The options as in `familiar run`: the board (`--board`, `--role`, `--extra`, `--port`), `--save`, `--duration`, `--dry-run` (the build and its file too), `--yes` (also to the warnings of the build). |

### `familiar board ...`

The boards: connected ports, your collection, board types and roles ([boards](#9-boards)).

| Command | What it does |
|---|---|
| `board list [--all]` | The connected boards: name, type, role and tools, or how to add an unknown one; the programs that use the port (`in use by picocom`), the last command run on the board (`last run: ...`) and your note. A board with several ports has a line for each of them. `--all`: also the boards of the collection that are not connected. |
| `board types` | The board types, where each comes from (`user` or `project`) and how to read the identifier. |
| `board add NAME [--port PORT] [--type TYPE] [--id ID] [--tools TOOL]...` | Adds a board to the collection. Without `--port`: the only unknown board that presents itself. Without `--type`: the type that fits its USB IDs. `--id`: for a board that does not present itself. For a board without a serial port `PORT` is its place in the list, e.g. `usb:3-6.2`. `--tools`: a tool it is flashed and debugged with, once for each ([tools](#which-commands-fit-a-board-tools)). |
| `board rename NAME NEW` | A new name; its roles in every profile follow it. |
| `board remove NAME [--yes]` | Removes a board from the collection, with its roles in every profile. Asks first. |
| `board role NAME ROLE`, `board role NAME --clear` | Sets or clears the role of a board in the profile of this run. A board with extra roles keeps its role: they go first. |
| `board role NAME --add-extra ROLE`, `board role NAME --remove-extra ROLE` | Gives a board an extra role, or takes it away ([roles](#roles)). The board needs a role first. |
| `board note NAME "NOTE"`, `board note NAME --clear` | Writes or clears your short note on a board of the collection ([notes](#notes)). |
| `board tools NAME TOOL...`, `board tools NAME --clear` | The tools a board of the collection is flashed and debugged with, e.g. `west jlink`; they replace those it has. `--clear`: none, so any command fits it ([tools](#which-commands-fit-a-board-tools)). |
| `board port BOARD PORT [--monitor] [--name NAME]`, `board port BOARD PORT --clear` | For a board with several ports: the one the monitor opens, and your name for it; `PORT` is its number, e.g. `04` or `usb/00` ([several ports](#several-ports-two-cables-no-port)). |
| `board link BOARD PORT --name NAME` | Links another USB device with a board: its second cable, or a USB-UART adapter. Its ports become ports of the board. |
| `board unlink BOARD NAME` | Takes a linked device away, with what you set for its ports. |
| `board history [NAME] [--last N] [--this-project]` | What was done with a board, or with all of them, the newest first ([the history](#the-history-of-the-boards)). `--last N`: how many (default 20). `--this-project`: only what was done in the project of this run. |
| `board monitor [--board NAME \| --role ROLE [--extra] \| --port PORT] [--baud N] [--save [FILE]] [--duration TIME] [--reconnect [TIME]] [--reset] [--yes]` | Shows what a board writes to its serial port ([the monitor](#the-monitor)). `--reconnect`: when the board goes away, waits for it and goes on. Never restarts the board, unless you give `--reset`: **with `--reset` the board restarts** (after your yes). |
| `board identify PORT [--type TYPE] [--yes]` | Runs `read_id` of the board type to read the identifier. **Interrupts the board:** shows what happens and asks first. |

### `familiar role ...`

The roles a board may have: those of the project and your own, in the profile ([roles](#roles)).

| Command | What it does |
|---|---|
| `role list` | Every role: what it means, where it is defined (the project or the profile), and the boards with it as their role or as an extra role. A role a board has but nobody defined gets a warning. |
| `role add NAME ["HELP"]` | Defines a role in the profile of this run, with what it means (optional, one line, at most 200 characters). |
| `role help NAME ["HELP"]` | Changes what a role of the profile means; without `HELP`: not said. |
| `role remove NAME` | Removes a role of the profile; not while a board has it. |

The roles of the project change in its file, not with these commands.

## 6. Profiles

A profile is one set of configuration for one project: e.g. `implab` for a public project and `private-x` for a
private one, each with its own settings and its own log. Profiles are files
`~/.config/familiar/profiles/<name>.toml`:

```toml
[familiar]
format = "v1"

[profile]
project = "/home/you/src/my-project"           # optional
config = "/home/you/configs/my-project.toml"   # optional

[paths]                                        # optional: your own paths, over the project
builds = "/mnt/ssd/my-project-builds"
logs = "/home/you/card-copies"

[defined_roles]                                # your own roles, with what they mean: familiar role add
node = "a weaker board, for tests"

[roles]                                        # the role of each board: familiar board role
nexus-desk = "nexus"
xiao-2 = "node"

[extra_roles]                                  # extra roles: familiar board role NAME --add-extra ROLE
xiao-2 = ["nexus"]
```

familiar writes this file itself (`profile create`, `profile path`, `board role`, `board rename`,
`board remove`, `role add`, `role help`, `role remove`, and the TUI): changes by hand are kept, comments are not.

**Which profile a run uses**, in this order:

1. `--profile NAME`;
2. the environment variable `FAMILIAR_PROFILE` (for one terminal: `export FAMILIAR_PROFILE=lab`);
3. the profile whose `project` folder holds the current folder; if several do, the deepest one;
4. `default_profile` in `~/.config/familiar/config.toml`;
5. `default`.

The profile is chosen on every run, never switched for the whole system, so several profiles can work at the same
time, e.g. one in each terminal. Switch profile in the TUI changes the profile of that window only
([the TUI](#10-the-tui)).

**Names:** letters, digits, `-` and `_` only. The name is part of file names (the profile, its log), so other
characters are refused.

## 7. Configuration files

### Which file is for what

Three files you choose between, and one question: **who is it for?**

| File | What it says | For whom |
|---|---|---|
| `~/.config/familiar/config.toml` | How familiar works on this computer, in every project: e.g. the folder of the saved outputs, the TUI as the default. | You |
| `~/.config/familiar/profiles/<name>.toml`, a profile | How you work with one project on this computer: the roles of your boards, your own folders. | You, in one project |
| `familiar.toml` in the project | What the project can do: commands, variants, board types, the roles there are. The same for everyone, kept in the repository. | Everyone in the project |

Next to them:

| File | What is in it | Who writes it |
|---|---|---|
| `pipelines.toml` in the project | The pipelines: commands one after another. `familiar.toml` names it: `pipelines = "pipelines.toml"` in `[project]`. | The project |
| `~/.config/familiar/boards.toml` | Your boards: name, type, identifier, note, tools. One list for all the projects. | familiar |
| `~/.config/familiar/board-types.toml` | How your boards are recognised ([board types](#board-types)). | You |
| `~/.config/familiar/trust/<profile>.json` | Which files you let run their commands ([trust](#trust)). | familiar, after your yes |

How they go together, with two projects:

```text
~/.config/familiar/  (yours)                     the projects  (in their repositories)

config.toml         one for all the projects
boards.toml         one for all the projects
board-types.toml    one for all the projects

profiles/weather.toml  ----------------------->  ~/src/weather/familiar.toml
profiles/garden.toml   ----------------------->  ~/src/garden/familiar.toml
```

### An example: one person, two projects

The same board, `desk`, is a station in one project and a pump in the other. All the files:

`~/.config/familiar/config.toml`, written by hand:

```toml
[familiar]
format = "v1"
default_profile = "weather"     # used outside the folders of both projects

[save]
folder = "~/logs/familiar"      # the saved outputs of every project, each profile in a folder of its own
```

`~/.config/familiar/boards.toml`, written by `familiar board add desk`:

```toml
[familiar]
format = "v1"

[[boards]]
name = "desk"
type = "esp32c6-usb"
id = "AA:BB:CC:00:00:01"
```

`~/.config/familiar/board-types.toml`, written by hand:

```toml
[familiar]
format = "v1"

[[types]]
name = "esp32c6-usb"
vid = "303a"
pid = "1001"
id = "usb-serial"
reset = "rts"
```

`~/src/weather/familiar.toml`, in the repository of the first project:

```toml
[familiar]
format = "v1"

[project]
name = "Weather"

[paths]
builds = "build"

[[roles]]
name = "station"
help = "measures outside"

[[commands]]
name = "build"
run = ["make", "OUT={builds}"]
```

`~/src/garden/familiar.toml`, in the repository of the second one:

```toml
[familiar]
format = "v1"

[project]
name = "Garden"

[[roles]]
name = "pump"
help = "waters the plants"

[[commands]]
name = "build"
run = ["make", "OUT={builds}"]
```

`~/.config/familiar/profiles/weather.toml`, written by `familiar profile create weather --project ~/src/weather`, then
`familiar profile path builds /mnt/ssd/weather-builds` and `familiar board role desk station`:

```toml
[familiar]
format = "v1"

[profile]
project = "/home/you/src/weather"

[paths]
builds = "/mnt/ssd/weather-builds"

[roles]
desk = "station"
```

`~/.config/familiar/profiles/garden.toml`, made the same way, without a path of its own:

```toml
[familiar]
format = "v1"

[profile]
project = "/home/you/src/garden"

[roles]
desk = "pump"
```

What comes of it:

| Where you are | Profile | The role of `desk` | `{builds}` |
|---|---|---|---|
| `~/src/weather` | `weather` | `station` | `/mnt/ssd/weather-builds`, from the profile |
| `~/src/garden` | `garden` | `pump` | `/home/you/src/garden/build`, the default |
| your home folder | `weather`, by `default_profile` | `station` | none: no project configuration is found there ([why](#the-project-configuration)) |

### I want to change…

| What | Where | How |
|---|---|---|
| The TUI opened by a bare `familiar` | `config.toml`, `[familiar] mode` | by hand |
| The folder of the saved outputs, of the histories, or of the archive | `config.toml`, `[save] folder`, `[history] folder`, `[archive] folder` | `familiar config path save FOLDER`, `config path history FOLDER`, `config path archive FOLDER`; in the TUI Settings, Paths |
| The role of a board | the profile, `[roles]` | `familiar board role NAME ROLE`; in the TUI Set role |
| My own folder for the builds, the scripts, … | the profile, `[paths]` | `familiar profile path builds FOLDER`; in the TUI Settings, Paths |
| A folder for this run only | nothing is written | `familiar --path builds=FOLDER run ...` |
| A role only I use | the profile, `[defined_roles]` | `familiar role add NAME`; in the TUI Roles, Add a role |
| A new command for everyone | `familiar.toml` of the project | `familiar command create NAME -- COMMAND`; in the TUI Project, New command; by hand |
| A role or a folder for everyone, a command that is there | `familiar.toml` of the project | by hand |
| A new type of board | `board-types.toml`; `familiar.toml` when everyone in the project has such boards | by hand |
| The name or the note of a board, the port of its monitor, its linked devices | `boards.toml` | `familiar board rename`, `board note`, `board port`, `board link`; in the TUI the details of the board |
| The tools of a board | `boards.toml` | `familiar board tools`; in the TUI Tools in the details of the board |

After a change by hand: `familiar config check`.

### What not to change by hand

| File | Leave alone | Why |
|---|---|---|
| `trust/<profile>.json` | all of it | An entry here skips the question before commands run. Use `familiar config trust`. |
| `boards.toml` | `name` | The roles in the profiles and the history know the board by its name. Use `familiar board rename`. |
| `boards.toml` | `id` | The board would not be recognised any more. |
| a profile | nothing is forbidden, but your comments go | familiar writes the whole file again at the next change. The commands are safer. |
| `familiar.toml` of a project you share | your own folders, the roles of your boards | They would be there for everyone. Put them in your profile. |
| every file | `format` | It says which version of the format the file has; it does not change the file. |

Often taken for one another:

- The role of a board is in the **profile**, not in `boards.toml`: there it would be the same in every project.
- The folder of the saved outputs is in **`config.toml`**, not in the profile.
- `project` in a profile says in which folder the profile is chosen. It does not name the configuration file: that is
  `config` ([below](#the-project-configuration)).

### The project configuration

What a project defines: its commands and their variants ([running commands](#8-running-commands)), board types and the
roles of its boards ([boards](#9-boards)). familiar takes the first of these:

1. `--config FILE`;
2. `config` in the profile;
3. the nearest `familiar.toml` in the current folder or in a folder above it (the way git finds `.git`).

Without any of them the run works without a project configuration. `familiar config check` shows which file is used.

**With `config` in the profile the current folder does not matter.** The profile brings the same project everywhere,
also in `/tmp`, and also in the folder of another project with a `familiar.toml` of its own:

```sh
familiar profile create samples --project-config ~/src/samples/familiar.toml
cd ~/src/garden
familiar --profile samples config check
#  project config: /home/you/src/samples/familiar.toml
```

So a profile with `config` is for a project you want at hand wherever you are. For work in the folder of the project,
`--project` alone is enough: the profile is chosen there, and the file is found there.

### The card of the project

What the project is, for someone who opens it for the first time, or after a year: `familiar project`, in the TUI
Project → Show the project. All of it is optional, and kept in `familiar.toml`:

```toml
[project]
name = "Weather"                        # default: the name of the folder
help = "a hub and the sensors that report to it"
notes = "doc/notes.txt"                 # a short text file

[paths]
wiring = "{project}/doc/wiring"         # where the drawings of the connections are

[[docs]]
name = "Hardware"
link = "doc/hardware.md"                # a file of the project, or an address: https://...

[[devices]]
name = "hub"
help = "collects what the sensors send"
group = "indoor"                        # the section it is shown in
board = "Seeed XIAO ESP32-C6"           # the model, as text
parts = ["SD card reader", "AHT10 sensor"]
docs = "doc/hardware.md#hub"            # as link in [[docs]]
wiring = "hub.txt"                      # the drawing, a text file in the folder wiring
```

```sh
familiar project hub
#  device  hub
#  help    collects what the sensors send
#  group   indoor
#  board   Seeed XIAO ESP32-C6
#  docs    doc/hardware.md#hub
#
#  parts:
#    SD card reader
#    AHT10 sensor
#
#  wiring (hub.txt):
#
#  XIAO D4 ---- SDA  AHT10
#       D5 ---- SCL
```

- **A device is a kind of device**, not each piece of it: the pieces are your boards, in your collection
  ([boards](#9-boards)). `board` is text to read, not a board type.
- **The list of the parts** comes from the devices by itself: each part, and the devices it is in. `AHT10` and `aht10`
  are one part.
- **The notes** are for what one often looks for: how to flash, which button to hold. The first 100 lines are shown, so
  the rest belongs in the documentation.
- **All of this goes to the repository**, so no passwords, PINs or names of networks: not in the notes either.
- The files are in the folder of the project. familiar only shows them: it opens no link and runs nothing from them,
  so a change in them does not ask about trust again. One that is missing is a warning.
- The folder `wiring` of a project must be inside the project. Only you may have it elsewhere: in `[paths]` of your
  profile, or with `--path`.

### What every file starts with

Every configuration file is TOML and starts with:

```toml
[familiar]
format = "v1"
```

- `format` is `v` and a whole number, now `"v1"`; the number changes only when old files no longer work.
- A file without this is refused: `not a familiar configuration`. So another TOML file, e.g. `pyproject.toml`, is
  never taken for a configuration by mistake.
- A format newer than this version of familiar knows is refused: the file stays as it is, familiar has to be
  updated.
- An unknown table or key, or a value of the wrong type, is an error with the file and the line, e.g.
  `config.toml:4: unknown key 'max_kb' in [log] (allowed: backups, max_kib)`.

### The user configuration: `~/.config/familiar/config.toml`

Optional; without it the defaults are used.

| Key | Default | Meaning |
|---|---|---|
| `[familiar] default_profile` | — | The profile used when nothing else chooses one ([profiles](#6-profiles)). |
| `[familiar] mode` | `"cli"` | What a bare `familiar` opens: `"cli"` (the help of the command line) or `"tui"` ([the TUI](#10-the-tui)). |
| `[log] max_kib` | `1024` | Size of the log of a profile, in KiB, before it is rotated. At least 1. |
| `[log] backups` | `3` | How many rotated logs are kept (`.1`, `.2`, …). |
| `[save] folder` | `~/.local/share/familiar` | Where the saved outputs go, in a folder for each profile ([saving](#saving-the-output)). A full path, or one that starts with `~`. |
| `[save] warn_after` | `"24h"` | A save (`--save`) that may run longer gets a warning ([saving](#saving-the-output)). A time like `12h` or `2d`, or `"off"`. |
| `[history] folder` | `~/.local/share/familiar` | Where the histories of the boards and of the pipelines are. A full path, or one that starts with `~`. |
| `[archive] folder` | `~/.local/share/familiar/archive` | Where the builds are kept ([the archive](#keeping-the-builds-the-archive)). A full path, or one that starts with `~`; it must be there. |
| `[monitor] reconnect` | no limit | How long a monitor waits for a board that went away: a time like `10s` or `5m`. In the TUI every monitor waits; in the command line only with `--reconnect`. |
| `[tui] boards_refresh` | `"2s"` | How often the TUI reads the boards again by itself: a time of at least `1s`, e.g. `5s` or `1m`. |
| `[tui] outputs` | `"main"` | Where a new output opens: `"main"`, a tile in Main, or `"tabs"`, a tab for each command and variant. The TUI sets it: View → Outputs in tabs, or in Main. |
| `[tui] views_in_tab` | `[]` | The views that open in a tab of their own: `"builds"`, `"history"`, `"library"`. The TUI sets it: the box tab, always open in a new tab ([builds in the TUI](#builds-in-the-tui)). |
| `[tui] theme` | the default of Textual | The colour theme the TUI starts with, e.g. `"nord"`. The themes come with Textual, the library the TUI is made with; the TUI sets the key when it closes, after you choose one with Theme in the palette (`Ctrl+P`, [keys](#keys)). The default theme takes the key away; a name this Textual does not have is a notification, and the default one is used. |

### Where the files are

| What | Where |
|---|---|
| User configuration, profiles | `$XDG_CONFIG_HOME/familiar/` (default `~/.config/familiar/`) |
| Board types, the collection of boards | `$XDG_CONFIG_HOME/familiar/board-types.toml`, `boards.toml` |
| Trust | `$XDG_CONFIG_HOME/familiar/trust/<profile>.json` |
| Logs, the list of the scripts used last | `$XDG_STATE_HOME/familiar/` (default `~/.local/state/familiar/`) |
| Saved output | `<profile>/` in `[save] folder`, or in `$XDG_DATA_HOME/familiar/` (default `~/.local/share/familiar/`) |
| Histories of the boards and of the pipelines | `board-history.jsonl`, `pipeline-history.jsonl` in `[history] folder`, or in `$XDG_DATA_HOME/familiar/` |
| The archive of the builds | `[archive] folder`, or `$XDG_DATA_HOME/familiar/archive/` |

Folders made by familiar are readable only by you (`700`); profile files, the collection of boards, trust files,
logs, histories, saved output and the archive too (`600`).

### Several people, another computer

**Several people in one project** share only what is in its repository: `familiar.toml`, and `pipelines.toml` when there
is one. So in these files write paths relative to the project, and put there the board types and the roles that
everyone needs. A type with the same name in your own `board-types.toml` is an error: take one of them away.

Each person then does this once:

```sh
git clone <the address of the project> ~/src/weather
familiar profile create weather --project ~/src/weather
cd ~/src/weather
familiar config check                # which files are used
familiar board add my-board          # a connected board goes into the collection
familiar board role my-board station # its role in this project
familiar run build                   # shows the commands of the file and asks whether you trust it
```

**The same person, another computer.** The projects come from their repositories. From `~/.config/familiar/` copy
`config.toml`, `boards.toml`, `board-types.toml` and the folder `profiles/`, those that are there, to the same folder on
the new computer. Then:

1. Correct the full paths, when the folders are elsewhere: `project`, `config` and `[paths]` in every profile,
   `[save] folder` and `[history] folder` in `config.toml`.
2. `familiar config check` in each project, then `familiar doctor`: what is missing on this computer.

What to leave out, and what to watch:

- **Do not copy `trust/`.** On a new computer familiar asks again, once for each file.
- `boards.toml` holds the identifiers of your boards: copy it privately, never put it in a repository.
- Logs, saved outputs and histories only if you need them ([where they are](#where-the-files-are)).

## 8. Running commands

The commands of a project are entries `[[commands]]` in its configuration:

```toml
[familiar]
format = "v1"

[project]
workdir = ".."        # where the commands run, relative to this file; default: the folder of this file

[paths]               # folders the commands use, relative to workdir
builds = "build"      # where builds go; default: "build"
scripts = "{project}/scripts"

[[variants.app]]      # a set of variants named app
name = "small"        # the name you give to familiar run
help = "the small application"
path = "app/small"    # any other keys: strings for the commands, here {app.path}

[[variants.app]]
name = "big"
path = "app/big"

[[commands]]
name = "build"
help = "build an application"
variant = "app"       # the command needs a variant of the set app
output = "{builds}/{app.name}"    # the folder it makes
run = ["west", "build", "-d", "{builds}/{app.name}", "{project}/{app.path}"]

[[commands]]
name = "test"
help = "all the tests"
low_priority = true   # the lowest CPU priority (nice 19): the computer stays usable
steps = [
    ["west", "twister", "-j", "{cpus_half}", "-T", "{project}/tests"],
    ["python3", "{scripts}/check.py"],
]

[[commands]]
name = "lines"
help = "count the lines of the logs"
shell = true
run = "cat {workdir}/logs/*.log | wc -l"
```

`familiar run build big` runs `west build -d /home/you/src/build/big /home/you/src/lab/app/big` in the folder
`workdir` (`/home/you/src`).

| Key of a command | Meaning |
|---|---|
| `name` | The name for `familiar run`: letters, digits, `-` and `_`. Required. |
| `help` | One line for the list of commands. |
| `group` | The group it is listed in, e.g. `"build"`, `"board"`, `"checks"`: letters, digits, `-` and `_` ([groups](#groups)). |
| `run` | One step: a list of arguments, the program first. |
| `steps` | Several steps, run one after another; the first that fails ends the command. Give `run` or `steps`. |
| `variant` | The set of variants the command needs; `familiar run COMMAND VARIANT`. |
| `output` | The folder the command makes, e.g. `"{builds}/{app.name}"` ([builds](#builds-and-other-outputs)). |
| `needs` | A file that must exist before the command runs, e.g. the image to flash. |
| `archive_flash` | The files to flash, kept with every build ([the archive](#keeping-the-builds-the-archive)). |
| `archive_info` | The files that say how a build was made, e.g. `.config`; kept with every build. |
| `board` | `true`: the command works on a board ([commands on a board](#commands-on-a-board)). |
| `interrupts` | With `board`: what happens to the board, e.g. `"The board restarts with the new firmware."`; shown and asked before the command runs. |
| `role` | The role of the board the command is for, e.g. `"nrf5340"`: on a board with another role it is a warning and a question ([another role](#commands-on-a-board)). The `role` of its variant goes first. With `[[roles]]` in the project, one of them. |
| `tools` | With `board`: the tools it needs on the board, e.g. `["west", "jlink"]`; on a board without all of them it is a warning and a question ([tools](#which-commands-fit-a-board-tools)). |
| `low_priority` | `true`: run with the lowest CPU priority. |
| `endless` | `true`: the command never ends by itself (a monitor, `tail -f`); for the warning on saving. |
| `args` | `true`: the command takes arguments after `--` ([arguments](#arguments-after---)). |
| `default_args` | With `args`: the arguments when none are given, e.g. `["{logs}"]`. |
| `shell` | `true`: `run` is a string (`steps` a list of strings) for `/bin/sh`, for what needs a shell: pipes, `*`, `$(...)`. |

**No shell by default.** Every argument goes to the program as it is: a value with spaces, `;` or `$` stays one
argument and is never run as a command. Use `shell = true` only for what needs it, and quote values there yourself.

**Values in the arguments:**

| Value | What it is |
|---|---|
| `{project}` | The folder of the configuration file. |
| `{workdir}` | The folder the commands run in. |
| `{builds}`, `{scripts}`, `{NAME}` | A path: the folder for builds, and every other path of `[paths]` ([paths](#paths)). |
| `{port}`, `{board}`, `{role}` | In a command with `board = true`: the port of the board, its name and its role (both empty for a board not in the collection). |
| `{probe}` | In a command with `board = true`: the USB serial number of the board, for a tool that chooses its programmer by it ([other makers](#boards-of-other-makers-with-zephyr)). familiar shows `{probe}`, not the number. |
| `{file}` | In the steps (and `default_args`) of a command with `needs`: the file of `needs`; with `familiar archive flash`, its copy in the archive ([flashing a kept build](#flashing-a-kept-build)). |
| `{cpus}`, `{cpus_half}` | The number of CPU cores, and half of it (at least 1). |
| `{SET.KEY}` | A key of the chosen variant, e.g. `{app.path}`, `{app.name}`. |
| `{{`, `}}` | The braces themselves. |

Every value is checked when the file is read: an unknown value, or a key missing in one of the variants, is an
error then (exit code 3), not in the middle of a long run. A variant may also have `programmer`, what its build is
flashed with ([tools](#which-commands-fit-a-board-tools)): a key for familiar, not a value for the steps.

### Adding a command

You can write a command in the file, or give it as you would run it in the terminal, after `--`:

```sh
familiar command create nrf-build --group nordic -- west build -b nrf5340dk/nrf5340/cpuapp -d build/nrf app
familiar command create nrf-flash --group nordic --role nrf5340 --interrupts "The board restarts." \
    -- west flash -d build/nrf --runner jlink --dev-id {probe}
familiar run nrf-flash
```

- The command goes to the end of `familiar.toml`; the rest of the file, with its comments, stays as it is. With
  `--dry-run` familiar only shows what it would write.
- It runs in `workdir`, not in the folder you are in now.
- `board = true` is added by itself when the command uses `{port}`, `{probe}`, `{board}` or `{role}`, or has
  `--interrupts`.
- `--role` writes `role`: a run on a board with another role is a warning and a question
  ([another role](#commands-on-a-board)).
- The file has changed, so familiar asks about [trust](#trust) before the next run.
- **Warnings**, and the command is written all the same: a port written as it is (`/dev/ttyACM3` may be another board
  next time); `--dev-id {port}` in place of `{probe}`; a command on a board without `--interrupts`, so without a
  question before it runs.

Variants, several steps, `needs`, `output` and `shell = true` are written in the file by hand. In the TUI:
[New command](#a-new-command-in-the-tui).

### Changing or removing a command

```sh
familiar command edit nrf-flash --about "flash the nRF5340 DK" --role nrf5340
familiar command edit nrf-flash -- west flash -d build/nrf --runner jlink --dev-id {probe}
familiar command remove nrf-flash
```

- **Only the lines of this command change**; the rest of the file stays as it is. What you give takes the place of what
  is written, `""` takes it away (`--group ""`); the rest of the command, e.g. its variants, `needs` or `archive_flash`,
  stays in its lines, with its comments.
- **First the lines that change, then a question** (`-` goes, `+` comes); `--yes` answers it, `--dry-run` only shows
  them. A comment in a line that changes goes with it: familiar says so first.
- `-- COMMAND` only for a command with one `run`, without a shell; one with `steps` or `shell = true` changes in the
  file. A command that gets `{port}`, `{probe}` or `--interrupts` gets `board = true` too.
- **Remove** asks first. A pipeline with a step on the command is a warning: until that step changes, familiar refuses
  the project (the error names the step). The history stays.
- A command written in an unusual way (e.g. `commands = [{ ... }]` in one line) is not changed: familiar says so and
  writes nothing. A new name: in the file, by hand.
- The file has changed, so familiar asks about [trust](#trust) before the next run.

In the TUI: `e` and `Delete` in the panel Commands ([a new command in the TUI](#a-new-command-in-the-tui)).

### Groups

With many commands, `group` puts them in groups, e.g. by what they do:

```toml
[[commands]]
name = "flash"
group = "board"
```

```sh
familiar run
#  build:
#    build        build a sample into build/<sample>
#  board:
#    flash        flash a built sample to a board
#    flash-erase  erase the whole flash of a board, then flash a built sample
#  other:
#    analyze      run the static analysis
```

The groups come in the order they first come in the file; the commands without a group come last, in `other`.
Without any group the list is one list, as before. The TUI shows the same groups as sections of its Commands
panel. A command whose steps run scripts from another place (e.g. `{scripts}/analyze.sh`) is grouped by what it
does; where its scripts are shows `familiar config check`, and in the TUI the details of the command.

### Paths

A path is a folder the commands use, by its name: `{builds}` for the builds, `{scripts}` for the scripts, `{logs}`
for the logs to check, any name you need. So the commands do not repeat it, and each place can be changed once:

```toml
[paths]
builds = "build"                # relative to workdir
scripts = "{project}/scripts"   # {project} and {workdir} may be used
logs = "card"
```

Each path comes from the last place that gives it:

1. the default: `builds` is `build` in `workdir` (the only path with a default);
2. `[paths]` of the project configuration, relative to `workdir`;
3. `[paths]` of the profile: your own places, e.g. builds on another disk, your own scripts, or the logs copied
   from a card to your computer (absolute, or relative to `workdir`); `familiar profile path` writes them, or
   Settings → Paths in the TUI;
4. `--path NAME=DIR` for one run, relative to the current folder, e.g. `familiar --path logs=/media/card run
   check-card`.

Names: lowercase letters, digits and `_`, not a name of another value (`project`, `workdir`, `cpus`, `cpus_half`,
`port`, `board`, `role`, `probe`). A command may use only the paths the project (or the profile) gives. `familiar config
check` shows every path and where it was set. A builds folder that is `/` or holds your home folder is refused.

### Arguments after `--`

A command with `args = true` takes arguments after `--`; they go at the end of the last step:

```toml
[[commands]]
name = "check-card"
help = "check the logs of a card"
args = true
default_args = ["{logs}"]      # without --: these
run = ["python3", "{scripts}/check-card.py"]
```

```sh
familiar run check-card                          # python3 .../check-card.py /home/you/src/card
familiar run check-card -- /media/card --all     # python3 .../check-card.py /media/card --all
familiar run check-card --                       # python3 .../check-card.py
```

The arguments replace `default_args`, they are not added to them; `--` with nothing after it runs without
arguments. Every argument stays one argument; with `shell = true` they are quoted for the shell. A command without
`args = true` refuses arguments after `--`.

**Twister: one scenario, several, or the failed ones again.** A command with `args = true` hands Twister what you
choose for one run. The example configuration ([examples/zephyr-samples](../examples/zephyr-samples/familiar.toml))
has one, on `native_sim` (no board):

```toml
[[commands]]
name = "twister"
group = "test"
args = true
output = "{builds}/twister"
run = ["west", "twister", "-p", "native_sim/native/64", "-O", "{builds}/twister",
       "-T", "{zephyr}/samples/hello_world", "-T", "{zephyr}/samples/basic/blinky"]
```

```sh
familiar run twister                                 # every scenario of the two samples
familiar run twister -- -s sample.basic.helloworld   # one scenario
familiar run twister -- -s A -s B                    # several
familiar run twister -- --only-failed                # only those that failed in the last run
```

`--only-failed` reads the result of the last run (`twister.json` in the folder of `-O`), so that folder is always
the same one; `output` makes it one of the outputs (`familiar output list`, `output remove`).

### Scripts

The scripts of a project are the files in the folder of the path `scripts` (`[paths]` of the project or the profile,
or `--path scripts=DIR`, also without a project configuration):

```sh
familiar script list
#  check-card.py  Check the logs of an SD card.
#  clean.sh       Remove the old logs.
familiar script run check-card -- /media/card
familiar --path scripts=~/dev/my-scripts script run new-tool
```

- `NAME` is the file name, or the name without its suffix when only one file has it. Only files in these folders run.
  Hidden files and `.pyc` files are left out.
- An executable file runs as it is; a `.py` file runs with the Python of familiar, a `.sh` file with `bash`.
- It runs in `workdir` (without a project: the current folder). The arguments after `--` go to the script as they
  are.
- Scripts need no trust: you choose the folder and the script yourself.

**Several folders.** Every path whose name starts with `scripts_` is one more folder of scripts, e.g. your own next to
those of the project:

```sh
familiar profile path scripts_card ~/dev/card
familiar script list
#  tools:
#    check-card.py  Check the logs of an SD card.
#    clean.sh       Remove the old logs.
#  card:
#    clean.sh       Remove the old logs.
familiar script run card/clean -- -n
```

A folder is called by its own name (`card`), not by the name of the path. When two folders have a script of the same
name, say which one: `several scripts are named 'clean': tools/clean.sh, card/clean.sh; give the whole name`.

**How to describe a script.** familiar takes the description from the script itself, from its start. In a shell script
it is the first block of comments, in Python the docstring:

```sh
#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Remove the old logs.
#
# Options:
#     -n   only show what would go

# this comment is not in the description any more
rm ...
```

```python
#!/usr/bin/env python3
"""Check the logs of an SD card.

Options:
    --all    every log, not only the last one
"""
```

- **The first line** is what the list shows, so let it say what the script does.
- The rest, e.g. the options, is shown in the TUI under the list of the scripts, with its indentation.
- `#!` and the licence line (`SPDX-License-Identifier`) are left out.
- An empty line ends the description. For a space inside it write a line with `#` alone.
- Only the first 200 lines of the file are read.
- A script without a description works too; the list shows only its name.

### Builds and other outputs

**Outputs.** `output` says which folder a command makes, per variant. With every variant built in its own folder,
all of them can be ready at once:

```sh
familiar run build big
familiar run build small
familiar output list
#  build small  build/small  412.3 MiB  modified 2026-12-07 10:42
#  build big    build/big    298.0 MiB  modified 2026-12-07 10:51
familiar output remove build small     # one variant; several: build small big; all of build: build --all
```

The list of builds alone: `familiar run build --list` shows every variant with its state, `familiar run build
--built` only the built ones. `familiar output list` is for all the outputs of all the commands, e.g. to clean up.

familiar removes only the folders `output` describes, and only after you answer `y`. An output must be inside
`workdir` or the builds folder, never one of them itself, and must not hold the project folder or your home folder:
else the configuration is refused when it is read. A link is removed, not what it points to; a link on the way
that leads out of these folders is refused. The builds folder itself may be a link, e.g. to another disk.

**Needs.** `needs` names a file the command needs, e.g. the image of a build:

```toml
[[commands]]
name = "flash"
variant = "app"
needs = "{builds}/{app.name}/zephyr/zephyr.bin"
run = ["west", "flash", "-d", "{builds}/{app.name}"]
```

- `familiar run flash --list` shows only the variants whose file exists, with its time: the builds ready to flash.
- `familiar run flash` without a variant takes the only one ready (and says which), or asks which one when several
  are ready. Without a terminal, give the variant.
- A missing file stops the run before anything starts, with a hint: `build/small/zephyr/zephyr.bin does not exist;
  make it with: familiar run build small`.

### Keeping the builds: the archive

A command with `archive_flash` or `archive_info` keeps every build it makes, whatever its result: a copy of the files
to flash, the files that say how it was built, its output and what it was made with. A build that worked yesterday
is still there after a new one, even when the build folder was made again.

```toml
[[commands]]
name = "build"
variant = "board"
output = "{builds}/{board.name}"
run = ["west", "build", "-p", "auto", "-b", "{board.west_board}", "-d", "{builds}/{board.name}",
       "{zephyr}/{board.path}"]
archive_flash = ["{builds}/{board.name}/zephyr/zephyr.hex", "{builds}/{board.name}/zephyr/zephyr.bin"]
archive_info = ["{builds}/{board.name}/zephyr/.config", "{builds}/{board.name}/build_info.yml"]
```

```sh
familiar run build nrf52840
#  ...
#  familiar: build nrf52840: kept in the archive: /home/you/.local/share/familiar/archive/Zephyr-boards/current/builds/nrf52840/nrf52840/nrf52840-2026-12-28T14-02-11
```

- `archive_flash`: the files to flash, copied to `files/`. `archive_info`: the files that say how the build was made
  (`.config`, `build_info.yml`, …), copied to `config/`. Both are lists of files and take the same values as `run`.
  A file that is not there is written down in `build.json` as missing; the build is kept all the same.
- What one build holds:

  | File | What is there |
  |---|---|
  | `build.json` | The ID, the tag (none unless you give one, [tags](#tags)), the command, the variant and its role, the result and the exit code, when it started and how long it took, the steps as they ran (with the arguments after `--`), the SHA-256 of the project configuration, and the name, size and SHA-256 of every file kept. |
  | `build.log` | The output of the build, every line with its time, as with `--save`. |
  | `files/` | The copies of `archive_flash`. |
  | `config/` | The copies of `archive_info`. |

- Where: `<archive>/<project>/<part>/builds/<role>/<variant>/<ID>/`. `<part>` is `current`, the last builds, or
  `archive`, the builds you keep for good ([keeping a build for good](#keeping-a-build-for-good)). `<project>` is the
  name on the [card](#the-card-of-the-project), else the name of the project folder; a character that is not a letter,
  a digit, `.`, `-` or `_` becomes `-`. The role is that of the variant, else that of the command; a build without
  one goes to `no-role/`, a command without a variant to `no-variant/`.
- **The ID of a build**: its variant and when it began, `nrf52840-2026-12-28T14-02-11`; `-2`, `-3` for another build
  in the same second; `no-variant-…` for a command without a variant; `SET.VARIANT-…` when the name of the variant is
  in several sets. It is the name of its folder and never changes.
- **A build for a board:** a command that works on no board, as `build` above, keeps its build without one.
  `--for BOARD` names the board of your collection it is for: `familiar run build nrf52840 --for nrf-1`. The history
  of that board then has it ([the history](#the-history-of-the-boards)), and the panel Builds of the TUI shows it
  with that board. When the role of the board is not the one of the build, familiar warns; the build is kept all
  the same. `--for` with a command that works on a board, or keeps no build, is an error.
- **current** keeps the last 25 builds of each role and variant; when there is one more, the oldest goes, and familiar
  says which; their copies in the archive stay. The archive itself has no limit.
- A build is written in a hidden folder and gets its name only when it is whole: a build stopped half way never looks
  like one that is done.
- The archive is yours only: its folders are `700`, its files `600`. A `.config` may hold the name and the password of
  a network: what is in the files never goes to the log.
- The folder of the archive: `~/.local/share/familiar/archive/` (`$XDG_DATA_HOME/familiar/archive/`), made with the
  first build. Your own: `familiar config path archive FOLDER`; that folder must be there.
- When the folder cannot be used, familiar says why in one line and asks whether to build without keeping it:

  ```
  familiar: the archive folder /home/you/arch does not exist (set with familiar config path archive; --clear: the default)
  Run build nrf52840 without keeping its build in the archive? [y/N]
  ```

  `--yes` says yes; without a terminal and without `--yes` nothing runs.

What is kept, where, and how much space it takes:

```sh
familiar archive info
#  archive folder: /home/you/.local/share/familiar/archive (from default), 48.2 MiB; free on its disk: 117.2 GiB
#  this project:   /home/you/.local/share/familiar/archive/Zephyr-boards, 16.5 MiB
#  current:        /home/you/.local/share/familiar/archive/Zephyr-boards/current, 12.4 MiB
#    the last 25 builds of each role and variant; the oldest go
#  archive:        /home/you/.local/share/familiar/archive/Zephyr-boards/archive, 4.1 MiB
#    the builds you keep for good: copies of builds of current (familiar archive add); no limit
#    none by themselves: [archive] keep = ["v*.*.*"] in the project configuration does it
#  command build (familiar.toml:94):
#    files/  {builds}/{board.name}/zephyr/zephyr.hex
#    files/  {builds}/{board.name}/zephyr/zephyr.bin
#    config/ {builds}/{board.name}/zephyr/.config
#    config/ {builds}/{board.name}/zephyr/zephyr.dts
#    config/ {builds}/{board.name}/build_info.yml
#    config/ {builds}/{board.name}/zephyr/runners.yaml
#  flash from the archive (familiar archive flash ID|latest COMMAND):
#    flash-esp-file (familiar.toml:123): its {file} is the copy of {builds}/{board.name}/zephyr/zephyr.bin
#    flash-jlink-file (familiar.toml:148): its {file} is the copy of {builds}/{board.name}/zephyr/zephyr.hex
#    flash-stlink-file (familiar.toml:179): its {file} is the copy of {builds}/{board.name}/zephyr/zephyr.hex
#  builds in current: 3
#    nrf52840/nrf52840  3  12.4 MiB
#  builds in the archive: 1
#    nrf52840/nrf52840  1  4.1 MiB
#  runs of pipelines in current: 0 (the last 25 of each pipeline, with their builds; the oldest go)
#  runs of pipelines in the archive: 0
```

The file and line are where the command is written; for a folder you set, the line in `config.toml`:
`archive folder: /home/you/arch (from config.toml:12)`.

The builds, the newest first:

```sh
familiar archive list
#  nrf52840/nrf52840 (3, 12.4 MiB):
#    nrf52840-2026-12-28T14-02-11  build  ok      v0.1.0  4.1 MiB  archived
#    nrf52840-2026-12-28T13-50-03  build  failed  -       4.0 MiB  -
#    nrf52840-2026-12-28T13-12-40  build  ok      -       4.3 MiB  -
```

Each build by its ID, then the command, the result, the tag, the size, and `archived` when the archive has a copy
(`--archived`: the builds of the archive, and `in current` when current has one). A build whose `build.json` cannot
be read is listed by its ID, with `build.json unreadable`. Sizes are those of the files, as in `familiar output list`.

In the TUI a run keeps its build too, and the folder is in Settings → Paths; the builds themselves are in the panel
and the window Builds ([builds in the TUI](#builds-in-the-tui)); `archive info` is in the command line.

### Keeping a build for good

current keeps only the last 25 builds of each role and variant. A build you want to keep, e.g. the one you gave to
someone, goes to the archive: a copy there stays until you remove it.

```sh
familiar archive add nrf52840-2026-12-28T14-02-11
#    nrf52840-2026-12-28T14-02-11  nrf52840/nrf52840  ok  4.1 MiB
#  copied 1 build(s) to the archive, 4.1 MiB
familiar archive list --archived
familiar archive remove nrf52840-2026-12-28T13-50-03
familiar archive remove nrf52840-2026-12-28T14-02-11 --archived
```

- `archive add` copies builds of current to `<archive>/<project>/archive/…/<ID>/`, with the same ID; current keeps
  its own. Every file of the copy is read again and checked before it gets its name: a copy that is not whole or not
  the same is never left. A build that is in the archive already is said and left out.
  `--dry-run` shows what would be copied, and copies nothing.
- A copy in current that is not the file kept (its SHA-256 is not the one in `build.json`) is a warning, and you
  decide; `--yes` says yes. Without a warning nothing is asked: a copy takes nothing away.
- A copy larger than the free space on the disk of the archive is a warning too (`WARNING: the copy takes … MiB,
  the disk of the archive has … GiB free: it may stop half way`), and you decide. A copy that stops half way never
  looks like a whole one.
- `archive remove` removes from current, or with `--archived` from the archive; a copy in the other stays. It shows
  the builds and their size and asks; `--yes` for scripts, `--dry-run` shows and removes nothing. A build that would
  go for good is a warning, shown with `--yes` too:

  ```
  WARNING: nrf52840-2026-12-28T13-50-03 is not in the archive: it goes for good; keep it first with familiar archive add nrf52840-2026-12-28T13-50-03
  WARNING: nrf52840-2026-12-28T14-02-11 is the last copy (it is not in current): it goes for good
  ```

- A build that cannot be copied or removed is said at the end, after the others are done.
- A build removed goes whole or not at all: its folder gets a hidden name first.
- When the oldest build leaves current over the limit, familiar says `(it is in the archive)` for one that has a
  copy.

### Tags

familiar gives a build its ID, and the ID never changes. A tag is a name you give the build: its version, e.g.
`v0.1.0`, `v0.1.0-rc1` or `v0.1.0-test`. A tag is not needed: a build without one is kept, copied and flashed like
any other.

```sh
familiar run build nrf52840 --tag v0.1.0-rc1
#  familiar: build nrf52840: kept in the archive (tag v0.1.0-rc1): /home/you/.local/share/familiar/archive/…
familiar archive tag nrf52840-2026-12-28T14-02-11 v0.1.0
#  tagged nrf52840-2026-12-28T14-02-11 v0.1.0 (was v0.1.0-rc1) in current and the archive
familiar archive list --tag v0.1.0
familiar archive add --tag v0.1.0
familiar archive flash latest flash-jlink-file --tag v0.1.0 --role nrf52840
```

- `--tag` works only with a command that keeps its build (`archive_flash` or `archive_info`). With any other command
  it is an error. `--tag ""` is the same as giving no tag.
- `archive tag ID TAG` changes the tag in the `build.json` of every copy of the build, in current and in the archive.
  `archive tag ID ""` takes the tag away. The ID and the folder stay the same. `build.json` is written whole or not at
  all, and `--dry-run` shows the change without making it.
- Many builds may have the same tag: a release `v0.1.0` is one build of each board.
- `--tag TAG` picks only the builds with that tag, in three commands:
  - `archive list` shows them, also with `--archived`;
  - `archive add` copies every build of current with that tag, so you give it no IDs;
  - `archive flash latest` takes the newest build with that tag in each role and variant, in current or in the
    archive.

  Without `--tag` these commands work on every build. `archive remove` has no `--tag`: you remove a build by its ID.
- A tag that git would not take as a tag name is only a warning, and familiar keeps the tag as you wrote it. Git does
  not take a space, `~ ^ : ? * [ \`, `..`, `@{` or `//`; a tag that starts with `-` or `.`; or a tag that ends with
  `.`, `/` or `.lock`. For example:

  ```
  WARNING: the tag 'v0.1 final' is not a name git takes for a tag (a space); it is kept as it is
  ```

- A tag with a control character (a new line, ESC, …) is refused, because familiar shows tags in the terminal and
  writes them to the log.

**Into the archive by itself.** The list `keep` in `[archive]` of the project configuration names the tags whose
builds go to the archive by themselves:

```toml
[archive]
keep = ["v?.?.?"]   # v0.1.0, not v0.1.0-rc1
```

- Each entry is a pattern as in file names: `*` is any text and `?` is one character. Upper and lower case differ.
  `*` also matches dashes, so `v*.*.*` matches `v0.1.0-rc1` too.
- When a build ends `ok` and its tag matches, familiar copies it to the archive right after keeping it, the way
  `archive add` does, and says so:

  ```
  familiar: nrf52840-2026-12-28T14-02-11: kept in the archive for good (tag v0.1.0 matches [archive] keep v?.?.?)
  ```

- `archive tag` with a matching tag copies the build too, if it is not in the archive yet. With `--dry-run`, familiar
  only says that it would.
- A failed build, or one without a tag, never goes to the archive by itself; copy it with `archive add ID`.
- Without `[archive] keep`, no build goes to the archive by itself. `archive info` shows the patterns and the line
  they are written on.

In the TUI: `t` in the panel or the window Builds ([builds in the TUI](#builds-in-the-tui)).

### Flashing a kept build

A command with `needs` that gives `{file}` to its steps flashes a build of the archive too: `{file}` is then the copy
kept with the build, not the file in the build folder.

```toml
[[commands]]
name = "flash-esp-file"
variant = "board"
needs = "{builds}/{board.name}/zephyr/zephyr.bin"
board = true
run = ["esptool", "--chip", "{board.device}", "--port", "{port}", "write-flash", "0x0", "{file}"]
```

```sh
familiar archive list
familiar archive flash esp32s3-2026-12-28T14-02-11 flash-esp-file --role esp32s3
familiar archive flash latest flash-esp-file esp32s3 --dry-run
#  build esp32s3-2026-12-28T14-02-11: /home/you/.local/share/familiar/archive/…/files/zephyr.bin
#  in /home/you/src/familiar-boards (board: esp-1 (role esp32s3)):
#    esptool --chip esp32s3 --port /dev/ttyUSB0 write-flash 0x0 /home/you/…/files/zephyr.bin
```

- `ID` is a build of current, else of the archive (`familiar archive list`, `--archived`). `latest` is the newest
  build in current of a variant of the command that holds its file; when builds of several variants fit, give the
  variant. With `--tag TAG`: the newest of that tag, in current or in the archive ([tags](#tags)).
- The copy is the file of `archive_flash` with the name of the file of `needs` (`zephyr.bin`). A build of another
  command or variant, or one without that file, is refused with what it is.
- The rest is as in `familiar run`: the board (`--board`, `--role`, `--port`), `--save`, `--duration`, `--dry-run`
  (it shows the build and its file too), `--yes`.
- A build that did not end `ok`, or a copy whose SHA-256 is not the one in `build.json`, is a warning before anything
  runs, and you decide. `--yes` says yes to it too; the warning is still shown and goes to the log.
- A flash from the archive keeps no new build. The history of the board has its ID:
  `flash-esp-file esp32s3, build esp32s3-2026-12-28T14-02-11`.
- Without the archive, `familiar run flash-esp-file esp32s3`, `{file}` is the file of `needs`.
- `{file}` in a command without `needs`, or in `output`, `needs`, `archive_flash` or `archive_info`, is an error of the
  file.
- `west flash` reads the build folder, so a command that flashes a kept build calls the tool itself. The
  `flash-*-file` commands of [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) do it with esptool,
  JLinkExe and the OpenOCD of the Zephyr SDK, with what each board needs in the key `device` of its variant
  ([without west](#flashing-without-west-j-link-and-openocd)).

In the TUI: `f` in the panel or the window Builds ([builds in the TUI](#builds-in-the-tui)).

### Trust

A project configuration says which programs familiar runs, so it is code, like a script. Before familiar runs
a command of a file for the first time, it shows every command of the file and asks:

```text
Trust familiar.toml and let familiar run these commands in profile lab? [y/N]
```

The answer is kept per profile with the SHA-256 of the file. When the file changes (e.g. after `git pull`),
familiar asks again. Without a terminal (a script, a pipe) it never decides for you: the run needs `--yes`, or it
is refused. `--dry-run` needs no trust: it runs nothing.

The file of the [pipelines](#pipelines) has a trust of its own: before the first run of a pipeline, and after every
change of that file, familiar shows its pipelines and asks about it too.

familiar does not watch what is in the scripts and programs the commands run: only these two files.

### Saving the output

The output of the programs goes to the terminal as it comes. `--save` also saves it to a file, every line with the
time of the computer in front:

```text
2026-12-06T18:02:11.348+01:00 west build: making build/xiao
```

Without `FILE`: a new file `<command>[-<variant>]-<date>T<time>.log` in `~/.local/share/familiar/<profile>/`, or in
`<profile>/` of your own folder (`[save] folder`, `familiar config path save`). An existing file is never overwritten: a
second one of the same second gets `-2` at the end of its name. With `--save` the programs write to a pipe, not to a
terminal, so some of them drop their colours.

`--duration TIME` stops the command after this time, e.g. to save 15 minutes of a monitor without filling the
disk. The program is asked to stop (SIGTERM), and after 5 seconds stopped for good (SIGKILL). Ctrl+C stops it the
same way, and `s` in the TUI.

There is no upper limit: a test of 2 days is `--duration 2d`. A save that may grow large gets one line of warning,
with the free space of the disk, and then runs (nothing is asked, nothing is stopped):

- `--duration` longer than `[save] warn_after` in the user configuration (default `24h`);
- a command with `endless = true` without `--duration`: its file grows until you stop it.

`warn_after = "off"` turns the warning off.

### Pipelines

A pipeline is a list of steps under one name, e.g. test, build, flash, watch the start. The pipelines are in a file of
their own, in the folder of the project; `familiar.toml` names it:

```toml
[project]
name = "Lab"
pipelines = "pipelines.toml"
```

`pipelines.toml`:

```toml
[familiar]
format = "v1"

[project]
name = "Lab"          # whose pipelines these are: the name in familiar.toml; required

[[pipelines]]
name = "check"
help = "test and build, flash the nodes, check their start"
steps = [
    { run = "test" },
    { run = "build", variant = "node" },
    { run = "flash", variant = "node", role = "node" },
    { monitor = true, role = "node", duration = "20s", save = true },
    { script = "check-log.py", args = ["{saved}"] },
]
```

**Running one.** Look first at what it would do, and on which boards:

```sh
familiar pipeline run check --dry-run
#  pipeline check, 5 steps, in /home/you/src/lab:
#  1. test
#       west twister -T /home/you/src/lab/tests
#  2. build node
#       west build -d /home/you/src/lab/build/node /home/you/src/lab/app/node
#  3. flash node  on role node
#       th1-balcony  /dev/ttyACM0
#         west flash --no-rebuild -d /home/you/src/lab/build/node --esp-device /dev/ttyACM0
#       th1-desk  /dev/ttyACM1
#         west flash --no-rebuild -d /home/you/src/lab/build/node --esp-device /dev/ttyACM1
#       th1-attic  not connected: skipped
#  4. monitor, 20s, saved  on role node
#  ...
familiar pipeline run check
```

- familiar asks **once**, before the first step: it shows this list and what will happen to the boards. A pipeline
  without a step on a board asks nothing. Before that comes the question about [trust](#trust), for a new or changed
  file. In a script both need `--yes`.
- The steps go one after another. The first that does not end well ends the pipeline; the steps after it do not run.
- At the end there is a summary: every step, its board, how it ended and how long it took.
- What can be checked is checked before the start: the names, the scripts, the boards. Whether the file a command
  `needs` is there is checked at its step, because a step before may make it.
- Ctrl+C ends the whole pipeline; in the TUI `s`.

**A step** is one of four things:

| Step | What it does | Other keys it takes |
|---|---|---|
| `run = "NAME"` | A command of the project. | `variant`, `args`, `role`, `extra`, `duration`, `save`, `parallel`, `delay` |
| `script = "NAME"` | A script, named as for `familiar script run` ([scripts](#scripts)). | `args`, `duration`, `save`, `delay` |
| `monitor = true` | Shows what a board writes ([the monitor](#the-monitor)). | `role`, `extra`, `reset`, `duration`, `save`, `parallel`, `delay` |
| `pipeline = "NAME"` | Another pipeline of this file, all its steps. | `delay` |

| Key | Meaning |
|---|---|
| `variant` | The variant, for a command that needs one. |
| `args` | A list of arguments, for a script and for a command with `args = true`. The [values](#8-running-commands) such as `{project}` and `{builds}` may be used, and `"{saved}"` (below). |
| `role` | The boards the step works on. Without it: the role of the variant, else that of the command. |
| `extra` | `true`: also the boards that have this role as an extra one. |
| `reset` | `true`: the monitor restarts the board first, as `--reset`. |
| `duration` | Ends the step after this time, e.g. `"20s"`. |
| `save` | `true`: saves the output to a new file, as `--save`. |
| `parallel` | `true`: on all its boards at once. |
| `delay` | Waits this long before the step, e.g. `"10s"`. |

**Boards.** A step names a role, never a board, so the same file works for everyone in the project. It is done on
**every** connected board that has this role as its main one, one board after another. A board that is not connected is
skipped, and the list says so; with no board at all the pipeline does not start. After a flash a board may be away for a
moment and come back on another port: the next step waits for it, at most 10 seconds.

**`duration`** has two meanings:

- The monitor and a command with `endless = true` never end by themselves: for them `duration` is how long they work,
  and after it the pipeline goes on. They must have it, unless they are the last step: then you end them. On several
  boards one after another the last step needs it too.
- For any other step it is a limit: a step that takes longer is stopped, and the pipeline ends there.

**Several things at once.** `parallel = true` does one step on all its boards at once. `parallel = [...]` is a group:
its steps start together, and the next step of the pipeline starts when all of them have ended:

```toml
steps = [
    { run = "flash", variant = "node", role = "node", parallel = true },
    { parallel = [
        { monitor = true, role = "hub", duration = "60s", save = true },
        { monitor = true, role = "node", duration = "50s", save = true, delay = "10s" },
    ] },
]
```

- Every line of the output has the name of its board or command in front: `th1-desk | ...`.
- When one fails, the others go on to their end; then the pipeline ends.
- A board may be in one step of a group only, and there are no groups in a group.
- While they work, familiar asks nothing: when another program takes a port in the meantime, that step fails.
- **familiar does not know whether a command may run several times at once; you do.** An example: `west flash` may build
  again before it flashes, and several at once in one build folder can break each other. Give it `--no-rebuild`.

**`delay`** is only a time: nothing is checked after it. It counts once for a step, not for each of its boards; in a
group from the start of the group. Next to `parallel = [...]` the whole group waits, and the `delay` of a step in it is
added to that. The time of `duration` starts after it.

**`{saved}`** stands for the files that the last step with `save = true` has saved, e.g. for a script that checks them.
It is an argument of its own (`"{saved}"`, not `"--file={saved}"`), and it becomes as many arguments as there are files:
one for each board; after a group, those of all its steps, in the order of the file.

**A pipeline in a pipeline.** `{ pipeline = "check" }` runs all the steps of another one, also in a group: then each
goes through its steps on its own and does not wait for the others.

```toml
[[pipelines]]
name = "all"
steps = [
    { parallel = [{ pipeline = "hub" }, { pipeline = "nodes" }] },
    { run = "report" },
]
```

- The steps are numbered `1.1`, `1.2`, and so on.
- A pipeline that runs others cannot be run by another one.
- One whose last step never ends (a monitor without `duration`) can only be the last step.
- `{saved}` inside it are only its own files; after it, the files of its last step that saves.

**A new pipeline** can be written by hand, or with `familiar pipeline create`:

```sh
familiar pipeline create quick --about "test and build the hub" \
    --step '{ run = "test" }' --step '{ run = "build", variant = "hub" }'
#  pipeline 'quick' added to /home/you/src/lab/pipelines.toml
#  see what it would run: familiar pipeline run quick --dry-run
```

It is checked first, and written at the end of the file; the rest of the file stays as it is. A project without such a
file gets one after your yes: familiar makes `pipelines.toml` and names it in `familiar.toml`. The file has changed, so
the next run asks about [trust](#trust).

**Changing or removing a pipeline:** `familiar pipeline edit NAME --step ... [--about HELP]` (the steps given take
the place of all its steps) and `familiar pipeline remove NAME`, as for a command
([changing a command](#changing-or-removing-a-command)): only its lines change, first the lines that change, then a
question. Another pipeline that runs it is a warning. In the TUI: `e` and `Delete` in the panel Pipelines.

**The history.** `familiar pipeline history` shows how the pipelines ended, and at which step:

```text
2026-12-15 13:35  check   failed  2m 05s  at step 3, flash node on th1-desk  run.check-2026-12-15T13-33-00
2026-12-15 13:20  builds  ok         41s                                     run.builds-2026-12-15T13-19-49
```

The last column is the ID of the run in the archive. It is one file for all the profiles ([where the files
are](#where-the-files-are)). It holds no arguments, folders or identifiers of boards. A pipeline run by another one
has an entry of its own. What a pipeline did with a board is also in [the history of the
boards](#the-history-of-the-boards).

### The runs of a pipeline in the archive

Every run of a pipeline is kept, whatever its result: what each step did, the builds its steps made and the output
of the other steps. A run that failed is often worth more than one that worked: it shows where.

```sh
familiar pipeline run check --tag v0.1.0-rc1
#  ...
#  familiar: build node: kept with the run of the pipeline (tag v0.1.0-rc1): build node-2026-12-29T14-02-15
#  ...
#  familiar: pipeline check: kept in the archive (tag v0.1.0-rc1): /home/you/.local/share/familiar/archive/Lab/current/pipelines/check/run.check-2026-12-29T14-02-11
```

- Where: `<archive>/<project>/<part>/pipelines/<pipeline>/<ID>/`, next to `builds/`, so you see what was built by
  itself and what in a pipeline. The ID is `run.`, the name of the pipeline and when it began:
  `run.check-2026-12-29T14-02-11`. `run.` tells it from the ID of a build.
- What one run holds:

  | File | What is there |
  |---|---|
  | `run.json` | The ID, the pipeline, the result, when it began and ended, how long it took, the profile, the project, the SHA-256 of `familiar.toml` and of the file of the pipelines, the version of familiar, the tag, and every step: its place (`2`, `2.1`), what it is, its variant and board, how it ended, how long it took, its log, the ID of its build. No ports and no serial numbers. |
  | `builds/<role>/<variant>/<ID>/` | The builds of its steps, each one as any build ([the archive](#keeping-the-builds-the-archive)), with its `build.log`. |
  | `logs/` | The output of every step that keeps no build (a monitor, a script, a command without `archive_flash`), every line with its time: `02-test.log`, `04-monitor-th1-desk.log`. Always, also without `save`, and with no limit of size. |

- A pipeline run by another one has no folder of its own: its steps are in the run of the one that runs it (`2.1`,
  `2.2`).
- The programs of the steps write to the log through a pipe, not to a terminal, as with `--save`: some of them drop
  their colours, and a program that asks something gets no answer.
- `--tag TAG` gives the tag to the run and to every build it keeps ([tags](#tags)). `[archive] keep` is not for
  runs: a run and its builds go to the archive only when you copy them, or with `--auto-archive`.
- current keeps the last 25 runs of each pipeline, with their builds. When there is one more, the oldest goes, and
  familiar says which, with `(it is in the archive)` for one that has a copy. The builds of runs do not count in the
  25 builds of a role and variant.
- When the folder of the archive cannot be used, familiar asks once, before the pipeline starts.
- `familiar pipeline history` shows the ID of the run at the end of its line.

**Into the archive.** A run stays in current until you copy it:

```sh
familiar pipeline run check --auto-archive
#  ...
#  familiar: pipeline check: copied to the archive (--auto-archive): /home/you/.local/share/familiar/archive/Lab/archive/pipelines/check/run.check-2026-12-29T14-20-40
familiar archive list --runs
#  check (2, 8.3 MiB):
#    run.check-2026-12-29T14-20-40  ok      5 step(s)  1 build(s)  -  4.2 MiB  archived
#    run.check-2026-12-29T13-40-02  failed  5 step(s)  1 build(s)  -  4.1 MiB  -
familiar archive add run.check-2026-12-29T13-40-02
familiar archive remove run.check-2026-12-29T13-40-02
```

- `--auto-archive` copies the run to the archive at its end, whatever its result, checked as by `archive add`. A copy
  that cannot be made is a warning with the command that makes it later; the pipeline ends as it did.
- `archive list --runs` shows the runs by pipeline, the newest first: the ID, the result, the steps, the builds (and
  `N removed` for builds you removed), the tag, the size, and whether the other part has a copy. `--archived` and
  `--tag` as for the builds.
- `archive add run.ID` and `archive remove run.ID` copy or remove the whole run, with its builds and logs, as for a
  build. `archive add --tag TAG` copies the runs of that tag too.
- A build of a run goes to the archive only with its run: `archive add` of its ID says which run to copy. You may
  remove it by itself, with a warning: the run keeps its result and its logs, and `archive list --runs` counts the
  build as removed.
- `archive list` shows the builds of runs too, with the run at the end of the line; `archive flash` (an ID or
  `latest`) and `archive tag` find them. A run gets its tag when it runs: `archive tag` is for builds.
- `archive info` shows the runs of each pipeline, in current and in the archive.

In the TUI a run of a pipeline is kept the same way; `R` on a pipeline asks for its tag and auto-archive
([builds in the TUI](#builds-in-the-tui)).

## 9. Boards

familiar knows your boards by three things, each kept where it belongs:

| What | Where | Example |
|---|---|---|
| **Board type**: how familiar recognises a board and where its identifier comes from | `~/.config/familiar/board-types.toml` (you write it), or `[[types]]` in the project configuration | `esp32c6-usb` |
| **The collection**: your name for a board, its type and identifier; one for every project | `~/.config/familiar/boards.toml` (familiar writes it) | `nexus-desk` |
| **Role**: what a board is in one project; extra roles, for the odd job | `[roles]` and `[extra_roles]` in the profile; the roles are defined in the project (`[[roles]]`) or in the profile (`familiar role add`) | `nexus` |

So one board can be the hub in one project and a test node in another. The boards familiar has been checked with
on real hardware: [tested boards](tested-boards.md).

### Board types

```toml
[familiar]
format = "v1"

[[types]]
name = "esp32c6-usb"
help = "ESP32-C6, built-in USB JTAG/serial"
vid = "303a"                    # USB vendor and product ID, hex, as lsusb shows them
pid = "1001"
id = "usb-serial"               # the board presents itself: its identifier is the USB serial number
reset = "rts"                   # how familiar board monitor --reset restarts it

[[types]]
name = "ch340"
help = "a board with a CH340 USB-serial chip"
vid = "1a86"
pid = "7523"
id = "ask"                      # it does not present itself
id_hint = "esptool.py --port {port} read_mac"               # how you read the identifier
read_id = ["esptool.py", "--port", "{port}", "read_mac"]    # what familiar board identify runs
read_id_resets = true           # reading it resets the board (default: true)
```

| Key | Meaning |
|---|---|
| `name`, `help` | The name of the type (letters, digits, `-`, `_`) and one line about it. |
| `vid`, `pid` | The USB IDs of the board: `lsusb` shows them as `303a:1001`. Required. |
| `id` | `"usb-serial"`: the board presents itself with a USB serial number (e.g. the built-in USB of ESP32-C6, where it is the MAC address). `"ask"`: it does not (e.g. CH340, CP2102): familiar cannot tell such boards apart by themselves. Required. |
| `id_hint` | How you read the identifier yourself; `{port}` is the port. |
| `read_id`, `read_id_resets` | The command `familiar board identify` runs, as a list of arguments with `{port}`, and whether it resets the board. |
| `reset` | How `familiar board monitor --reset` restarts the board: `"rts"` (familiar pulses the RTS line of the port, as esptool does: for ESP32 and boards with an auto-reset circuit), or a command as a list of arguments with `{port}`, e.g. `["picotool", "reboot", "-f"]`. Without it familiar does not restart boards of this type. |
| `monitor_port` | For a board with several ports: the number of the one the monitor opens, e.g. `"04"` ([several ports](#several-ports-two-cables-no-port)). |
| `serial_port` | `false`: a board without a serial port, e.g. an ST-LINK/V2. Without it familiar does not see such a board. Default: `true`. |

A project may bring its own types (`[[types]]` in its configuration), e.g. the board it is made for. The same type
name in your file and in the project is an error: rename one of them.

### Adding boards

A board that presents itself: connect it, and

```sh
familiar board list
#  /dev/ttyACM0: unknown board (Espressif), type esp32c6-usb, id …; add it: familiar board add NAME --port /dev/ttyACM0
familiar board add nexus-desk
familiar board role nexus-desk nexus
familiar board list
#  /dev/ttyACM0: nexus-desk (esp32c6-usb, role nexus)
```

From then on it is recognised by itself, in any USB socket.

A board that does not present itself: read its identifier (the MAC address, a sticker, …), by hand as `id_hint`
says, or with `familiar board identify PORT`, and give it with `--id`:

```sh
familiar board add th1-balcony --port /dev/ttyUSB0 --id 58:e6:c5:00:00:00
```

When such a board is connected, `board list` shows which boards of the collection it may be. familiar never reads
the identifier by itself: reading it resets many boards. Boards are never recognised by the USB socket they are in.

**Names.** The name of a board goes to the logs; its identifier does not ([the log](#11-the-log-of-a-profile)).
So do not put the MAC address or the serial number in the name: a name like `nexus-desk` or `th1-balcony` is
safer. familiar warns when a name looks like an identifier.

### Several ports, two cables, no port

A board is one USB device with all its ports, so a board with several of them is one entry, with a line for each port:

```sh
familiar board list
#  /dev/ttyACM2 (3 ports): nordic-1 (nrf5340dk, role nrf5340)
#      port 00: /dev/ttyACM0
#      port 02: /dev/ttyACM1
#      port 04: /dev/ttyACM2 (logs, monitor)
#  /dev/ttyACM3 (2 ports): esp-1 (esp32s3-devkitc, role esp32s3)
#      port 00: /dev/ttyACM3 (monitor)
#      port usb/00: /dev/ttyACM4
#  usb:3-6.2: stm-1 (stm32f429i-disc1, role stm32, no serial port)
```

**The port of the monitor.** The name of a port, `/dev/ttyACM2`, may change; its number on the board, `04`, does not:

```sh
familiar board port nordic-1 04 --monitor --name logs    # for this board
familiar board monitor --board nordic-1                  # opens 04
familiar board monitor --board nordic-1 --port 00        # another one, this time; a name works too: --port logs
```

`monitor_port = "04"` in the [board type](#board-types) says it for every board of the type; what you set for a board goes
first. When nothing is set, familiar asks which port. When the port that is set is not there, it says so, and never
takes another one instead. The same port is `{port}` in a command.

**A second cable, or a USB-UART adapter.** For the computer it is a separate device. Link it with the board once:

```sh
familiar board link esp-1 /dev/ttyACM4 --name usb        # its port is now usb/00 of esp-1
familiar board unlink esp-1 usb
```

familiar knows the device again in any socket. When only a part of a board is connected, the list says
`1 of 2 devices`. What the USB of the processor itself says of itself may depend on the program: when the same socket
shows up as an unknown device, link it again under the same name. An adapter without a serial number of its own gets a
warning: any device like it is taken for this one.

**No serial port.** familiar sees such a board only when its type has `serial_port = false`. Its place in the list is
`usb:...`; it can be flashed, has a role and a history, but no monitor.

### Notes

Your own short note on a board of the collection, e.g. what is special about it:

```sh
familiar board note xiao-2 "loose USB socket"
familiar board list
#  /dev/ttyACM1: xiao-2 (xiao-esp32c6, role sample); note: loose USB socket
familiar board note xiao-2 --clear
```

One line, at most 200 characters, without control characters. It is kept in `boards.toml` with the board, so it
is the same in every project. **A note never goes to the log**, only that it changed
(`board note changed: xiao-2`): write in it what you like. In the TUI: Edit note in the details of a board.

### Roles

Every board has one role in a profile, and may have extra roles:

```sh
familiar board role xiao-1 nexus                  # its role
familiar board role xiao-2 node                   # a weaker board ...
familiar board role xiao-2 --add-extra nexus      # ... that is a nexus now and then
familiar board list
#  /dev/ttyACM0: xiao-1 (xiao-esp32c6, role nexus)
#  /dev/ttyACM1: xiao-2 (xiao-esp32c6, role node +nexus)
```

**A board is chosen by its role.** `--role nexus` takes xiao-1 only; xiao-2 counts only when you ask for it with
`--extra`:

```sh
familiar run flash hub --role nexus --extra       # xiao-1 or xiao-2: familiar asks which
```

So you never change the role of a board for one test, and never forget to change it back. An extra role is never
the role of the board, nor twice in the list; to take the role away (`--clear`), take the extra roles away first.

**Which roles there are.** A role is defined in the project, where it comes with the project:

```toml
[[roles]]
name = "nexus"
help = "the hub"
```

or by you, in the profile:

```sh
familiar role add node "a weaker board, for tests"
familiar role list
#  nexus  the hub
#      from familiar.toml; role of: xiao-1; extra role of: xiao-2
#  node   a weaker board, for tests
#      from profile default; role of: xiao-2
```

When roles are defined, a board may have only those, so a typo is caught at once (`no role 'nexsu' (roles: nexus,
node); add it: familiar role add nexsu`). With none defined, any name. What a role means is your own text, as a
note: it never goes to the log.

### The history of the boards

familiar writes down what it did with each board of the collection, so you can see what you flashed last, and where:

```sh
familiar board history
#  2026-12-15 13:20  xiao-2  renamed from spare               profile samples
#  2026-12-15 12:41  xiao-1  flash blinky        failed       Zephyr samples, profile samples
#  2026-12-15 10:05  xiao-1  monitor             interrupted  Weather, profile lab
#  2026-12-15 10:03  xiao-1  flash hub           ok           Weather, profile lab
familiar board history xiao-1 --last 50
familiar board history --this-project
```

- **One history for all the profiles**, as the boards are the same in all of them. Each line names the project and the
  profile it was done in.
- **What is in it:** commands on a board, the monitor and `board identify`, each with how it ended; a flash of a kept
  build, with its ID ([flashing a kept build](#flashing-a-kept-build)); a build kept by a run on it, or for it with
  `--for` (`build xiao for the board, kept ID`); a board added, renamed or removed; a change of its role. The history
  follows a board to its new name.
- **What is not:** notes, identifiers, arguments after `--`, folders. A board that is not in the collection has no
  history.
- familiar knows what it ran, not what is on the board now: another tool may have flashed it since.
- `--this-project` is the project of this run, known by its name ([which project](#the-project-configuration)).
- It is a file on your computer, `board-history.jsonl` ([where](#where-the-files-are)); `familiar config path history`
  puts it elsewhere.

`familiar board list` shows the last command run on each board: `last run: flash blinky (failed), 2026-12-15 12:41`. In
the TUI: the column Last run, `h` on a board, and the menu Boards; the history of a board opens in a tab of its own
with the box tab ([builds in the TUI](#builds-in-the-tui)).

### The library

Which project has this board, and where did I use that sensor? The library answers it from all your projects at once:

```sh
familiar library
#  boards:
#    xiao-1  xiao-esp32c6  Weather (hub), profile samples (sample)
#    xiao-2  xiao-esp32c6  profile samples (spare, +sample)
#
#  modules:
#    AHT10 sensor    Weather (hub, sensor)
#    SD card reader  Weather (hub)
familiar library xiao-1            # its roles in every profile, when it was used last
familiar library "AHT10 sensor"    # the devices it is in, their documents
```

- **The boards** are those of your collection, with their roles in every profile.
- **The modules** are the parts of the devices in the cards of the projects ([the card](#the-card-of-the-project)).
  `AHT10 sensor` and `aht10 sensor` are one module.
- **Which projects:** the ones your profiles name (`project` or `config`), and the one of this run. A project without a
  profile is not seen.
- Nobody keeps the library by hand, and it changes nothing. A file that cannot be read is a warning; the rest is shown.

### Choosing a board

Every command that works on a board (a command with `board = true`, `familiar board monitor`) chooses it the same
way:

| Option | Which board |
|---|---|
| `--board NAME` | The board of the collection with this name. |
| `--role ROLE` | The board with this role in the profile. |
| `--role ROLE --extra` | Also a board with it as an extra role. |
| `--port PORT` | The board on this port, also one not in the collection. Also the number of a port of a board (`04`, `usb/00`) or your name for it (`logs`), alone or with `--board` or `--role`. |
| none | The board that is connected, when there is only one. |

When more than one board fits, familiar asks which one. A board that does not present itself cannot be told apart
from others of its type, so familiar asks which board of the collection it is every time, unless `--board` says
it. Without a terminal familiar never guesses: it refuses and says which option would choose.

### Commands on a board

```toml
[[variants.app]]
name = "hub"
role = "nexus"                  # the build of this variant is for boards of this role

[[commands]]
name = "flash"
variant = "app"
needs = "{builds}/{app.name}/zephyr/zephyr.bin"
board = true
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["west", "flash", "-d", "{builds}/{app.name}", "--esp-device", "{port}"]
```

```sh
familiar run flash hub --role nexus
#  familiar: nexus-desk (role nexus): The board restarts with the new firmware: what runs on it stops.
#  flash hub on nexus-desk (role nexus)? [y/N]
```

How to flash is up to the project (west, esptool, picotool, openocd, …): familiar chooses the board, warns and
asks, and gives the command `{port}` or `{probe}`.

- **Another role.** When the variant has a `role` that the board has neither as its role nor as an extra role,
  familiar says so ("The build node is for il-th1, this board is nexus.") and asks. It does not refuse: you decide.
  The same for a board without a role ("…, this board has no role."). A command without variants, or whose
  variant has no `role`, can have its own `role`: "The command nrf-flash is for nrf5340, this board is nexus."
- **The port in use.** Only one program can use a serial port at a time. Before a command on a board, familiar
  checks who has the port open (`familiar board list` shows it: `in use by picocom`). Another program: familiar
  says which one and does nothing ("close it first"). A `familiar board monitor` in another terminal: familiar offers
  to stop it, after your yes; its saved output stays. Within the TUI a monitor is not stopped: it gives the port to the
  command and goes on after it ([the monitor](#the-monitor)).
- **A command that does not say which board.** When it uses no value of the board and another board of the same USB
  maker is connected, familiar warns that the tool may take that one.

### Boards of other makers with Zephyr

`west flash` is the same for every board; what differs is how the tool under it finds the right one:

| Board | What chooses it | In the command |
|---|---|---|
| ESP32, with esptool | the serial port | `--esp-device {port}` |
| Nordic DK, with its J-Link | the serial number of the programmer | `--runner jlink --dev-id {probe}` |
| STM32F429I-DISCO, with its ST-LINK and OpenOCD | the serial number of the programmer | `--runner openocd --cmd-pre-init "adapter serial {probe}"` |

```toml
[[commands]]
name = "flash-jlink"
variant = "board"
needs = "{builds}/{board.name}/zephyr/zephyr.hex"
board = true
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["west", "flash", "-d", "{builds}/{board.name}", "--runner", "jlink", "--dev-id", "{probe}"]
```

`{probe}` is the number of the main USB device of the board, so with two J-Links connected each board gets its own
firmware. It is an identifier: familiar shows `{probe}` in its place, also with `--dry-run`. **The tool itself may print
the number**, e.g. `west` when a flash fails: look at such output, or a file saved with `--save`, before you share it. A
board that has no such number, or has only its linked device connected, is refused.

The example [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) has all of it for five boards: XIAO
ESP32-C6, ESP32-S3-DevKitC-1, nRF5340 DK, nRF52840 DK and STM32F429I-DISCO. One `build`, a flash for each of the three
ways, and `flash-*-file`, which flash without west, also a kept build ([flashing a kept build](#flashing-a-kept-build));
the board types, and a pipeline that builds, flashes and watches all of them. What to install first (compilers,
modules of Zephyr, J-Link, OpenOCD, udev rules) is in its notes: `familiar project --notes`. Its flash commands
have `tools` and its variants `programmer`: give your boards their tools with `familiar board tools`
([tools](#which-commands-fit-a-board-tools)).

### Flashing without west: J-Link and OpenOCD

`west flash` needs a build folder of Zephyr. A file from anywhere (another build system, a build of the archive) is
flashed by the tool itself. familiar gives it the file and the board; the rest is the command line of the tool.

```toml
[paths]
openocd = "/usr"                # where OpenOCD is: bin/openocd and share/openocd/scripts under it

[[variants.app]]
name = "nrf52840"
device = "nRF52840_xxAA"        # what JLinkExe -device calls the chip
programmer = "jlink"

[[variants.app]]
name = "stm32"
device = "board/stm32f429discovery.cfg"   # a board file of OpenOCD
programmer = "stlink"

[[commands]]
name = "flash-jlink-file"
variant = "app"
needs = "{builds}/{app.name}/app.hex"
board = true
tools = ["jlink"]
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["sh", "-c", '''s=$(mktemp --suffix=.jlink) && trap 'rm -f "$s"' EXIT &&
printf 'ExitOnError 1\nr\nloadfile "%s"\nr\ng\nq\n' "$0" > "$s" &&
JLinkExe -device "$1" -if SWD -speed 4000 -USB "$2" -autoconnect 1 -NoGui 1 -CommanderScript "$s"''',
       "{file}", "{app.device}", "{probe}"]

[[commands]]
name = "flash-stlink-file"
variant = "app"
needs = "{builds}/{app.name}/app.hex"
board = true
tools = ["stlink"]
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["{openocd}/bin/openocd", "-s", "{openocd}/share/openocd/scripts", "-f", "{app.device}",
       "-c", "adapter serial {probe}", "-c", "program {file} verify reset exit"]
```

```sh
familiar run flash-stlink-file stm32 --dry-run
#  in /home/you/src/lab (board: disco-1 (role stm32)):
#    /usr/bin/openocd -s /usr/share/openocd/scripts -f board/stm32f429discovery.cfg -c 'adapter serial {probe}' -c 'program /home/you/src/lab/build/stm32/app.hex verify reset exit'
```

- **JLinkExe** reads its commands only from a file: the command writes a temporary one and removes it when it ends
  (`trap`). The file holds only the path of the image; the number of the J-Link goes as `-USB {probe}`, so with
  several connected each board gets its own image. `ExitOnError 1`: a step that fails ends JLinkExe with an error,
  so familiar sees a failed run, not `ok`. With `--dry-run` this command shows its whole script, in quotes.
- **OpenOCD** takes the programmer by `adapter serial {probe}`. `-f` is the board file of the variant; `program
  {file} verify reset exit` flashes, checks and restarts. On a board where a running program makes connecting fail,
  add `-c "reset_config srst_only srst_nogate connect_assert_srst"` before `program`
  ([common problems](#13-common-problems)).
- **`{file}`** is the file of `needs`, or with `familiar archive flash` its copy in the archive
  ([flashing a kept build](#flashing-a-kept-build)). **`{probe}`** is the USB serial number of the board: familiar
  shows `{probe}`, not the number.
- `device` is a key of the variant like any other (`{app.device}`); `programmer` and `tools` tell you when a command
  does not fit the board ([tools](#which-commands-fit-a-board-tools)).
- The tools themselves (J-Link Software, OpenOCD, udev rules for the programmers) you install yourself; familiar runs
  them, it does not bring them. [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) has both for its
  boards, with the OpenOCD of the Zephyr SDK.

### Which commands fit a board: tools

A board can be flashed in several ways (west, esptool, JLinkExe, OpenOCD), and a board has some of the tools for it,
not all. Say which ones, and familiar tells you when a command needs another:

```toml
[[variants.board]]
name = "stm32"
programmer = "stlink"           # what its build is flashed with: a name, or a list

[[commands]]
name = "flash-jlink"
board = true
tools = ["west", "jlink"]       # what it needs on the board; only in a command with board = true
```

```sh
familiar board tools nordic-1 west jlink     # the tools of a board of the collection; --clear takes them away
familiar board add nordic-2 --tools jlink    # or when it is added
```

- **A board fits a command** when it has all the tools of the command. A board without `tools`, or a command without
  them, fits any.
- **A variant fits a command** when one of its `programmer` is a tool of the command. A variant without `programmer`
  fits any. `programmer` is for familiar, not a value for the steps: `{board.programmer}` is an error.
- **Said, never refused.** Before a run on a board that does not fit, familiar says why and asks, as with
  another role: "This board uses jlink; flash-esp needs west, esptool." or "The variant stm32 is flashed with
  stlink; flash-jlink uses west, jlink." `familiar run COMMAND --list` marks a variant that does not fit, and
  `pipeline run --dry-run` shows the warning under the board, not as a problem.
- **In the TUI** what does not fit the highlighted board is greyed, with why at the end of its help; nothing is hidden
  ([boards in the TUI](#boards-in-the-tui)).
- The names are yours: letters, digits, `-` and `_`. familiar knows none of them; a tool of a board that no command of
  the project needs is a warning, and it is written all the same (it may be one for another project).

### Actions that interrupt a board

A command with `interrupts`, `familiar board identify` and `familiar board monitor --reset` interrupt what runs on
a board. Every such command says
first what happens, runs only after you answer `y`, and writes your decision to the log as a user action (e.g.
`user action: flash hub on nexus-desk (role nexus)`), so a restart does not look like a failure later. In a script
it needs `--yes`, or it is refused. `--dry-run` shows the board and the steps, and runs nothing.

### The monitor

`familiar board monitor` shows what a board writes to its serial port:

```sh
familiar board monitor --role nexus
familiar board monitor --board th1-balcony --save --duration 12h
```

- Read only: nothing is sent to the board. Ctrl+C ends it.
- **The monitor never restarts the board by itself.** Linux turns the DTR and RTS lines on when it opens a port;
  familiar turns them off right after, RTS first, because DTR off with RTS on is the reset of ESP32 boards. So
  opening the port does not restart the board: what runs on it goes on, and the monitor shows what comes from now
  on.
- A board with several ports: [which one it opens](#several-ports-two-cables-no-port). A board without one has no
  monitor.
- `--baud N`: the speed of the port, default 115200.
- `--save [FILE]`, `--duration TIME`: as in `familiar run` ([saving](#saving-the-output)); without `FILE` the
  file is `monitor-<board>-<date>T<time>.log`. Without `--duration`, `--save` gets a warning: a monitor never
  ends by itself.
- When the board goes away (unplugged, or its USB restarts), the monitor ends with exit code 1, unless you give
  `--reconnect` (below).

**`--reset`: the board restarts.** To see the start of a board from its first line, give `--reset`. Then familiar
**restarts the board**, and what runs on it stops. It is done only when you ask for it, the way the `reset` of the
board type says ([board types](#board-types)):

- `reset = "rts"`: familiar opens the port first, then restarts the board, so the monitor shows the start from the
  first line;
- a command: it runs first, then familiar opens the port (the first lines of the start may be missed).

As every action that interrupts a board, `--reset` says first what happens and asks (`--yes` in a script), and
writes `user action: reset of <board> for the monitor` to the log. A board type without `reset` is refused: familiar
does not guess how to restart a board.

```sh
familiar board monitor --role nexus --reset
#  familiar: nexus-desk (role nexus): --reset: familiar restarts the board right after it opens the port: what runs
#  on the board stops, and the monitor shows its start from the first line.
#  Monitor with a reset on nexus-desk (role nexus)? [y/N]
```

**`--reconnect`: the monitor waits for the board.** Without it the monitor ends when the board goes away: a cable, or a
reset of a board whose USB is in the processor itself. With it the monitor waits and goes on when the board is back, on
any port:

```sh
familiar board monitor --board th1-balcony --reconnect --save     # waits as long as it takes
familiar board monitor --board th1-balcony --reconnect 10s        # at most 10 seconds each time
#  familiar: monitor: th1-balcony (role node) went away: waiting for it, at most 10s (Ctrl+C ends it)
#  familiar: monitor: th1-balcony (role node) is connected again on /dev/ttyACM1, after 1.2 s
```

- **The time is the limit of one gap.** It is not how often familiar looks, nor how long the whole monitor works (that
  is `--duration`, which also runs while it waits). After each gap it counts from the start again.
- Without a time: `[monitor] reconnect` of [config.toml](#the-user-configuration-configfamiliarconfigtoml), or no limit.
  That setting alone does not turn the waiting on in the command line: give `--reconnect`.
- When the board does not come back in time, the exit code is 1; after `--duration` it is 4, as always.
- Only the computer looks for the port, ten times a second; nothing is sent to the board. The port is free meanwhile, so
  you can flash the board.
- The output goes on in the same file. The gap is marked with two lines: `--- familiar: the board went away ---` and
  `--- familiar: connected again after 1.2 s ---`.
- **What the board writes before its port is open again is lost**, often the first lines of its start. To see the whole
  start, use `--reset`. A board with a USB-serial chip of its own usually keeps its port during a reset, so there is no
  gap.
- A board is known again by its USB serial number. One that does not present itself is known only by its port: any board
  on that port is taken for it.

In the TUI every monitor waits like this. It also gives its port to another action there, e.g. a flash, and goes on when
that has ended. A monitor that is a step of a [pipeline](#pipelines) does not wait: when the board goes away, the step
fails.

A monitor that decodes crashes (e.g. `west espressif monitor`) needs the build that runs on the board; it is a
command of the project with `board = true` and `endless = true`. **`west espressif monitor` always restarts the
board when it starts** (it has no option to leave it running), so such a command needs `interrupts`, which says
it:

```toml
[[commands]]
name = "monitor-decode"
variant = "app"
needs = "{builds}/{app.name}/zephyr/zephyr.elf"
board = true
endless = true
interrupts = "The monitor of Espressif restarts the board when it starts: what runs on the board stops."
shell = true
run = 'cd "{builds}/{app.name}" && west espressif monitor -p "{port}" --enable-address-decoding -e "{builds}/{app.name}/zephyr/zephyr.elf"'
```

## 10. The TUI

The TUI is a window in the terminal over the same familiar: the same profiles, configuration files, boards, trust,
warnings and log as the command line. It needs Textual ([install](#2-install)).

```sh
familiar tui     # or a bare familiar, with [familiar] mode = "tui" in the user configuration
familiar cli     # the help of the command line, also with mode = "tui"
```

### First steps in the TUI

Start it in the folder of the project. The panel Commands has the focus, so the keys work at once:

1. Up and Down choose a command. Under it are its variants: Tab goes there, or click one.
2. For a command that works on a board, choose the board in the panel Boards on the left.
3. `d` shows what would run, and runs nothing.
4. `r` runs it. familiar asks the same questions as in the terminal; the output comes in a tile at the bottom.
5. `m` opens the monitor of the highlighted board, in a tile of its own.
6. `s` stops what runs in the tile chosen, `x` closes the tile, `q` quits.

`F2` opens the menu and `F1` shows all the keys. Everything works with the mouse too: one click chooses, a double click
shows the details.

### The window

**The bar at the top:**

- `≡ Menu` ([the menu](#the-menu)).
- The tabs: `0: Main` with the panels, and the others when there are any ([tiles and tabs](#tiles-and-tabs)).
- On the right: the profile (a click switches it), the project (a click shows it), how many boards are connected, how
  many actions run. In a narrow window some of these are left out.

**The panels**, in Main:

- **Boards**, on the left: name, role, port, the last run, the start of the note and type, in sections: connected, busy,
  unknown, not connected. Next to the port of a busy board is what uses it: `ttyACM0  picocom` is another program,
  `ttyACM0  monitor here` an action of this TUI. A board with several ports or linked devices has an arrow, `▸`: Right
  or a click on it opens a row for each port, Left closes them. `(3)` after the name is the number of ports, `(1/2)`
  says that one of its two devices is not connected.
- **Builds**, under Boards: the builds of current, in All, Single and Pipelines (`B`)
  ([builds in the TUI](#builds-in-the-tui)).
- **On the right one of three**, changed with `c` or a click on its title:
  - **Commands** in their groups ([groups](#groups)), and under them **Variants**: what is built (time, size) or ready;
    what does not fit the highlighted board (its tools) or the command (the `programmer` of a variant) is greyed, with
    why at the end of its help, and the title says the board: `· for nordic-1 (jlink)`
    ([tools](#which-commands-fit-a-board-tools));
  - **Scripts**: the ones used last, then every folder ([scripts](#scripts)); under them what the highlighted script
    says of itself;
  - **Pipelines**: each with how it ended last, and under them its steps ([pipelines](#pipelines)).

**The outputs**, at the bottom: a tile for every run, dry run and monitor.

**What is read again, and when.** The boards are read again by themselves every `[tui] boards_refresh` (2 seconds when
not set). `F5` also reads what is built, the scripts, and how the pipelines ended last. **After you change a
configuration file by hand** (`familiar.toml`, `pipelines.toml`, the profile), `F5` is not enough: choose Settings →
Check the configuration. It reads the files again and the TUI uses them at once; when a file is wrong, it shows why and
goes on with what it had.

### The menu

`F2` or a click opens it. Up and Down choose, Right or Enter goes in, Left goes back, Esc closes.

| Menu | Item | What it does |
|---|---|---|
| Project | Show the project | The card of the project ([below](#the-project-and-the-library)). |
| | Create a configuration | A new `familiar.toml`, as `familiar config init`. |
| | New command | A window that adds a command ([below](#a-new-command-in-the-tui)). |
| | Edit the command, Remove the command | The highlighted command, as `e` and `Delete` in the panel Commands. |
| | New pipeline | A window that makes a pipeline ([below](#scripts-and-pipelines-in-the-tui)). |
| | Edit the pipeline, Remove the pipeline | The highlighted pipeline, as `e` and `Delete` in the panel Pipelines. |
| | Outputs (list, remove) | The folders the commands have made, to tick and remove. |
| | Builds | The builds and the runs of current and of the archive (`b`, [below](#builds-in-the-tui)). |
| Profile | Show the profile | Why it was chosen, its files, its log and its paths. |
| | Switch profile | Another profile, for this window only (`p`). |
| | Create a profile | As `familiar profile create`; then it asks whether to switch to it. |
| Roles | Show the roles | Every role, what it means, and the boards with it. |
| | Add a role, What a role means, Remove a role | The roles of the profile. Those of the project change in its file. |
| Boards | History | What was done with all the boards, and how the pipelines ended. |
| Library | | Your boards and the modules of all your projects ([below](#the-project-and-the-library)). |
| View | Refresh, Zoom the output, Move the output to a tab, Close what ended, Scripts, pipelines | The same as `F5`, `z`, `t`, `X`, `c`. |
| | Rename the tab | A new name for the tab shown (not for Main). |
| | Outputs in tabs, or in Main | A new output in a tab for each command and variant, or in Main again; kept in `config.toml` (`[tui] outputs`). |
| Settings | Paths | Every folder familiar uses, where it is set, and a change of it. |
| | Check the configuration | Reads the configuration files again and shows them, as `familiar config check`. |
| | Trust the configuration | As `familiar config trust`. |
| | Check the setup (doctor) | As `familiar doctor`. |
| Help | Keys, About familiar | All the keys (`F1`); the version and the licence. |
| Quit | | As `q`. |

### Keys

The keys that work on a highlighted row (`r`, `R`, `d`, `m`, `M`, `o`, `a`, `h`, `c`, `Delete`, and in the panel
Builds `Space`, `t`, `f`) do nothing while the panels are hidden: in another tab than Main, or with a tile zoomed.

| Key | What it does |
|---|---|
| **General** | |
| `q` | Quits. While actions run it asks once whether to stop all of them; while tiles or views in a tab are open, it asks too: what they show goes. |
| `F1`, `F2`, `F5` | The keys; the menu; refresh. |
| `p` | Switches the profile of this window (not while an action runs). |
| `Ctrl+P` | The command palette. **It comes with Textual**, the library the TUI is made with, and so do its commands (Theme, Keys, Maximize, Screenshot, Quit) and every colour theme; familiar adds nothing to it. familiar only keeps the theme you choose with Theme: the TUI starts with it the next time ([`[tui] theme`](#the-user-configuration-configfamiliarconfigtoml)). |
| `Tab`, `Shift+Tab` | The next item, the one before. |
| `Enter`, a double click | The details of a board, a command, a script or a pipeline. |
| `Esc` | Closes a menu or a window. |
| **Run** | |
| `c` | Commands, then Scripts, then Pipelines on the right side. |
| `r` | Runs the highlighted command (its highlighted variant, on the highlighted board), script or pipeline. |
| `R` | Runs a command or a script with options (Shift+r); a pipeline with its tag and auto-archive. |
| `d` | Dry run: what would run, in a new tile; nothing runs. |
| `e` | Changes the highlighted command or pipeline: its window, filled in ([below](#a-new-command-in-the-tui)). |
| `Delete` | In the panels Commands and Pipelines: takes the highlighted one out of its file (asks first). |
| `s` | Stops the action of the tile chosen, the way Ctrl+C does in the terminal. |
| **Boards** | |
| `Right`, `Left` | Open and close the ports of a board with several. On the row of a port `m` and `o` open this port; the other keys work on the whole board. |
| `m` | The monitor of the highlighted board; it never restarts the board. |
| `M` | The monitor with a restart of the board first, after your yes, as `--reset` (Shift+m). |
| `o` | The monitor with options. |
| `a` | Adds the highlighted unknown board to your collection. |
| `h` | The history of the highlighted board. |
| `Delete` | Removes the highlighted board from your collection (asks first). |
| **Builds** | |
| `b` | The window Builds: the builds and the runs of current and of the archive. |
| `B` | The next tab of the panel Builds: All, Single, Pipelines (Shift+b). |
| `Space` | In the panel Builds (while it has the focus) and in the window Builds: marks the highlighted build or run, or takes its mark away. `a`, `Delete`, `t` and `f` below work there too. |
| `a`, `Delete` | Copies the marked ones (none: the highlighted one) to the archive; removes them (asks first). |
| `t`, `f` | The tag of the highlighted build; flashes it on the highlighted board. |
| **View** | |
| `0` to `9` | Shows the tab with this number. |
| `z` | The tile chosen in the whole window; again `z`: back. |
| `t` | Moves the tile chosen to another tab, or to a new one. |
| `x`, `X` | Closes the tile chosen, or on the tab of a view the view and its tab; closes every tile of the tab that ended (Shift+x). |

### Runs in the TUI

- **The same questions as in the terminal**, as windows: trust, what happens to a board, which variant. `No` has the
  focus and `Esc` is no, as `[y/N]` in the terminal; `y` is yes.
- **Several actions at once**, e.g. a monitor on each board and a build, but not the same one twice
  (`monitor xiao-1 is running: wait until it ends`). Their questions come one at a time, each with the action that asks:
  `asked by: run flash hello_world on xiao-1`.
- **With options** (`R` for a run, `o` for a monitor): the arguments after `--`, saving the output, a time after which
  it stops; for a monitor also a restart first. The window remembers them for this command, script or board until you
  quit. An empty field of arguments means no arguments, not `default_args`. A command that keeps its build also
  has the field tag; a pipeline: its tag and auto-archive ([builds in the TUI](#builds-in-the-tui)).
- **The programs get no input.** A script that asks something must be run in a terminal.
- **The mark of a tile** says how it goes: `…` runs, `↻` waits for its board, `✓` done, `✗` failed, `■` stopped.
- A tile keeps the last 10 000 lines. For the whole output save it to a file ([saving](#saving-the-output)).
- **Enter on a command** shows its steps as written in the file, and every folder it uses with the place that gives it.

### The monitor in the TUI

It is the same monitor as in the command line ([the monitor](#the-monitor)), at 115200 baud. Two things it does by
itself:

- **It waits for its board.** When the board goes away (a cable, a restart), the tile gets `↻`, and the monitor goes on
  when the board is back. How long it waits at most says `[monitor] reconnect` of
  [config.toml](#the-user-configuration-configfamiliarconfigtoml); when not set, there is no limit.
- **It gives its port to another action.** When you flash a board whose monitor runs here, familiar says so before its
  question: `The port is used here by monitor xiao-1: it will wait, and go on when this ends.` After the flash the
  monitor goes on in the same tile, also when the flash failed. With a pipeline it waits for the end of the whole
  pipeline.

`s` ends the monitor for good, also while it waits. The first lines a board writes after a flash may be lost, because
the monitor comes back a moment later; `M` shows the whole start.

Only a monitor gives its port up. When another action uses it, e.g. a flash, the second one is refused:
`port ... is in use here by ...: wait until it ends`. A `familiar board monitor` in another terminal is stopped, after
your yes, and does not come back.

### Tiles and tabs

- **A tile** is the output of one action. A click chooses it (or Tab), and `s`, `x`, `t`, `z` work on it: its frame has
  another colour. The arrows, Page Up and Page Down scroll it. A tile closes only after its action has ended.
- **A tab** is a group of tiles. `0: Main` has the panels and is always there. The others, at most nine, have the whole
  window for their tiles, and go when their last tile is closed.
- **`t` moves a tile** to another tab or to a new one, e.g. `monitors`; what runs in it goes on. The name may be empty:
  then the tab has only its number.
- **The dot** at a tab: something runs in it. A red one: something failed; it blinks until you go there.
- **Outputs in tabs** (View → Outputs in tabs, or in Main): a new output goes to the tab of its command and
  variant, one for each, and you stay where you are. `[tui] outputs` in config.toml keeps it.
- **A view in a tab:** Builds, the history and the library in a tab of their own
  ([builds in the TUI](#builds-in-the-tui)). `t` moves no tile there; `x` or Esc closes it.
- Going to another tab, or a zoom, stops nothing.

### Scripts and pipelines in the TUI

**Scripts** (`c`): `r` runs the highlighted one, `R` with arguments and options, `d` shows what would run. When the
panel is empty because no folder is set, give one in Settings → Paths, `+ new path`, with the name `scripts`.

**Pipelines** (`c` again): `r` runs the highlighted one after one question, `R` with its tag and auto-archive, `d`
shows every step and its boards. Enter shows what each step runs, and its history.

A pipeline has a tab of its own. One tile shows its whole course and the summary at the end. Steps that work at once
(`parallel`) also have a tile for each board or pipeline. `s` on any of these tiles stops the whole pipeline.

**A new pipeline:** Project → New pipeline.

1. Give its name and what it does.
2. **Add step**, and choose what it does: a command, the monitor, a script or another pipeline. Left and Right change
   the tab, Enter chooses.
3. Fill in its fields: the variant, the board, the arguments, the times, whether to save the output. **You choose a
   board, but the file gets its role**: the step will work on every connected board with this role, and the window names
   them. A board without a role is not on the list.
4. `start together with the step before` puts the step in one group with it (`parallel`); the list shows it with a `+`.
5. Enter changes a step, Delete removes it, the buttons Up and Down move it.
6. **Save** checks everything, shows what will be written, and asks. With an error the window stays, with all you typed.

**Changing a pipeline:** `e` in the panel Pipelines, Edit in its details, or Project → Edit the pipeline: the same
window with its steps; its name stays. Save shows the lines that change and asks. `Delete` takes it out, after a
question.

Pipelines that are in the file are changed by hand ([pipelines](#pipelines)).

### A new command in the TUI

Project → New command, or New command in the details of a board (then it starts as a flash):

1. Give its name, the [group](#groups) it is listed in and what it does. With an empty group a build goes to `build`, and
   a flash to `flash`. **Role**: the role of the board it is for (`role`), `(no role)`, or `+ new role`, which
   defines one in the profile, together with the command after your yes. With `[[roles]]` in the project, only
   its roles, without `+ new role`. From the details of a board the window starts with the role of the board.
2. Choose `build`, `flash` or `other`. A flash has one more field: what happens to the board. familiar shows it and asks
   before each run.
3. Paste the command as it works in the terminal, also in several lines that end with `\`. The window says in which
   folder it will run. **Insert {port}** and **Insert {probe}** put the value of the board at the cursor: the port for
   esptool, the number of the programmer for J-Link and ST-Link.
4. **Save** checks it, shows what would be written, with the warnings, and asks. At an error the window stays, with all
   that is in it.

There is no shell under it, so `|`, `&&`, `>` or `$NAME` outside single quotes are refused: write such a command in the
file, with `shell = true`. The rest is as in the command line ([adding a command](#adding-a-command)).

**Changing a command:** `e` in the panel Commands, Edit in its details, or Project → Edit the command: the same
window, filled in; its name stays, and an empty group is none. **Save** shows the lines that change (`-`, `+`) and
asks; with nothing changed the window says so. A command with several steps or a shell changes in the file.
`Delete` takes it out, after a question; a pipeline that runs it is a warning
([changing a command](#changing-or-removing-a-command)).

### Boards in the TUI

- **Details** (Enter): name, type, roles, note, tools, state, port, maker, USB IDs, the last run, and how the board is
  identified. **The identifier is hidden:** Show id (`i`) shows it in this window only, and the log gets `board id shown
  on screen: NAME`, without the identifier. With `--debug` it is shown at once.
- **The buttons in the details:** Set role, Extra roles (only for a board that has a role), Edit note, Rename, Remove,
  History, Tools (its tools by spaces, e.g. `west jlink`; empty takes them away), New command
  ([above](#a-new-command-in-the-tui)). After a new name the roles in every profile follow it. Remove asks first.
- **Ports** (for a board with several ports or linked devices): choose a port to give it a name or to make it the one of
  the monitor, or unlink a device.
- **Link with a board** (in the details of an unknown one): its second cable or an adapter becomes a part of a board you
  have ([two cables](#several-ports-two-cables-no-port)).
- **A new role where a role is chosen:** `+ new role` at the end of the list asks for its name and what it means, and
  the board gets it.
- **Add a board** (`a`, or in the details): its name, and a role from the list; its type, when several fit; under the
  roles the tools it has, by spaces (Tab gets there; it may stay empty). For a board that does not present itself there
  is also a field for its identifier. **Read id** (when its type has `read_id`) reads it: this interrupts the board, so
  it asks first, and then shows in the window what the program wrote ([adding boards](#adding-boards)).
- **The history** (`h`): what was done with the board in this project, and in the other tab in all of them, the last 100
  in each ([the history](#the-history-of-the-boards)).

### Builds in the TUI

The builds and the runs that familiar keeps ([the archive](#keeping-the-builds-the-archive)) are in two places: the
panel Builds under Boards, and the window Builds.

**The panel Builds** shows the builds of current, grouped by role and variant, the newest first: ID, command, result,
tag, size, Run (in All and Pipelines: the run of a build of a pipeline) and Archived (`yes` when the archive has a
copy). It has three tabs: `B` goes to the next one, or click on its name in the title.

- **All:** every build of current.
- **Single:** the builds kept outside the pipelines.
- **Pipelines:** the builds of the runs of the pipelines, with their run.

Single and Pipelines show the builds of the highlighted board of your collection: kept by a run on it, kept for it
(`--for`), or flashed on it from the archive. The title ends with its name. With no such board highlighted, they show
every build.

**The window Builds** (`b`, or Project → Builds) has four tabs: Current builds, Current runs, Archive builds, Archive
runs. Each shows how many it holds. Over them is one line: the search, only failed, the box tab (below), and Close at
its end. The history and the library have the same line on top. Under it a line says what current and the archive
take, how many builds and runs each has, and the free space on the disk:
`current: 12.4 MiB, 3 build(s), 1 run(s) · archive: 4.1 MiB, 1 build(s), 0 run(s) · free: 117.2 GiB`. It is read
again after a copy, a removal or a tag.

- `/` goes to the search. It leaves the rows that have that text in every tab: an ID, a role, the name of a board with
  that role, a variant, a command, a result, a tag, a pipeline.
- **only failed** leaves the ones that did not end ok.
- Up and Down choose a row, Left and Right the tab.
- **Enter** shows what a build or a run holds: its ID, tag, command, result, time, size, steps and files. **Show the
  log** shows the end of its log. For a run, **Show a log** asks which step.

**The keys, in the panel and in the window:**

- **Space** marks a row, or takes its mark away (`●`).
- **`a`** copies the marked builds (none marked: the highlighted one) to the archive, as `familiar archive add`.
  Those in the archive already are left out.
- **`Delete`** removes them, after a question with the list and their size. In current, when one has no copy in the
  archive, **Copy to the archive first** copies them, then removes them.
- **`t`** changes the tag of the highlighted build; an empty tag takes it away. A run gets its tag when it runs
  ([tags](#tags)).
- **`f`** flashes the highlighted build on the highlighted board of the panel Boards, with a command that can flash
  it. When several can, familiar asks which; one that does not fit the board or the build has why after its name,
  and may be chosen all the same. Before that, the same questions come as with `familiar archive flash`
  ([flashing a kept build](#flashing-a-kept-build)). The window closes, and the output is in a tile of Main
  (with the outputs in tabs: in the tab of its command).

`t` and `f` work on one build. With some rows marked, they still take the highlighted one, and say so.

**Keeping a build:**

- **`r` on a command that keeps its build** and works on no board, with a board of your collection highlighted, keeps
  the build for that board, as `--for` does. The tile says `for BOARD`.
- **`R`** on such a command also has the field tag.
- **`R` on a pipeline** asks for the tag of the run, and whether to copy it to the archive at the end (auto-archive).
  **Dry run** shows what it would run.

**In a tab of its own:** the window Builds, the history (`h` on a board, or the menu Boards → History) and the
library have the box **tab** in the line on top. It means: always open in a new tab. With it ticked, they open from
then on in a tab of their own, not over the panels.
familiar keeps that in [config.toml](#the-user-configuration-configfamiliarconfigtoml) (`[tui] views_in_tab`). Each
has one tab: opened again, e.g. the history of another board, it shows there in place of the one before, read anew.
Opened from another window, e.g. the details of a board, they still come in a window; so they do when no tab number
is left. `x` or Esc closes the tab.

### The project and the library

- **Project → Show the project**, or a click on the project at the top: the card ([the card](#the-card-of-the-project))
  in tabs: overview, devices, parts, roles and boards, documents, notes. A tab with nothing in it is not shown. Enter on
  a device shows its parts and the drawing of its connections; Left and Right scroll a wide one.
- **Project → Create a configuration** asks for a folder and makes `familiar.toml` there. When this TUI already works
  with another file, it offers to create a profile for the new one.
- **Project → Outputs** lists the folders the commands have made, with their size. Tick the ones to remove; it asks
  first. Not while a command runs; a monitor does not matter.
- **Library** ([the library](#the-library)): the tabs Boards and Modules, and on top one line: the search, the box
  tab ([in a tab of its own](#builds-in-the-tui)) and Close. `/` goes to the search, which looks in both; Enter goes
  back to the list. The name of each tab says how many were found. Up and Down choose, Left and Right the tab, Enter
  shows where it is used. A tab Warnings is there only when a file cannot be read.

### Profiles and settings

- **Switch profile** (`p`): another profile for this window only; other windows and terminals keep theirs. Not while an
  action runs. `--config` and `--path` of the start do not carry over: the new profile decides. The log of each profile
  gets the switch.
- **Settings → Paths**: every folder with the place that sets it. Enter changes one, `+ new path` adds one. `save` and
  `history` are for every profile (`config.toml`), and they do not change while an action runs; the others are for this
  profile. The folder must be there; an empty field takes away what was set. The TUI uses the change at once.
- **Check the configuration** and **Check the setup (doctor)** read the configuration files again first, so not while an
  action runs.

### The command line and the TUI

The same core is under both, so the rules, questions and log are the same; some things only one of them does.

| What | Command line | TUI |
|---|---|---|
| Run a command, dry run | `run`, `run --dry-run` | `r`, `d` |
| Arguments after `--`, `--save`, `--duration` | yes | `R`; for a monitor `o` |
| Several actions at once | one in each terminal | yes, in tiles and tabs |
| A program that asks something | yes | no: it gets no input |
| The scripts | `script list`, `script run` | the panel Scripts (`c`) |
| The pipelines: list, run | `pipeline list`, `pipeline run` | the panel Pipelines (`c`) |
| A new command | `command create` | Project → New command; New command in the details of a board |
| Change or remove a command | `command edit`, `command remove` | `e`, `Delete` in the panel Commands; Edit, Remove in its details |
| A new pipeline | `pipeline create` | Project → New pipeline |
| Change or remove a pipeline | `pipeline edit`, `pipeline remove` | `e`, `Delete` in the panel Pipelines; Edit, Remove in its details |
| The history of the pipelines | `pipeline history` | Enter on a pipeline; Boards → History |
| The monitor, with a restart | `board monitor`, `--reset` | `m`, `M` |
| The monitor waits for its board | with `--reconnect` | always |
| The speed of the port | `--baud` | 115200 |
| The boards | `board list [--all]` | the panel Boards, read again by itself |
| The identifier of a board | `board list` for an unknown one; for yours it is in `boards.toml` | Enter, Show id |
| Add a board that presents itself | `board add` | `a` |
| Add a board that does not present itself | `board add --id` | `a`, with its identifier |
| Read the identifier | `board identify` | Read id in the window of `a`, for a board not in the collection |
| The port of the monitor, the names of the ports | `board port` | Ports in the details |
| A port for one run | `--port` | `m` or `o` on the row of the port |
| Link, unlink a USB device | `board link`, `board unlink` | Link with a board; Ports |
| Rename, remove a board, its note | `board rename`, `board remove`, `board note` | Rename, Remove (`Delete`), Edit note |
| The tools of a board | `board tools`, `board add --tools` | Tools in the details; the field in Add a board |
| The role and the extra roles of a board | `board role` | Set role, Extra roles |
| A board by its role | `--role`, `--extra` | the highlighted board |
| The history of the boards | `board history` | `h`; Boards → History |
| The board types | `board types` | the type in the details of a board |
| The roles: list, add, what they mean, remove | `role ...` | the menu Roles |
| The project, the library | `project`, `library` | Project → Show the project; Library |
| A new configuration | `config init` | Project → Create a configuration |
| The profiles: list, create, show | `profile list`, `create`, `show` | `p`; the menu Profile |
| Another profile | `--profile`, for one run | `p`, for the window |
| The folders | `profile path`, `config path` | Settings → Paths |
| Trust, the check, the doctor | `config trust`, `config check`, `doctor` | the menu Settings |
| The outputs | `output list`, `output remove` | Project → Outputs |
| JSON | `--json` | no |
| Answers for scripts | `--yes` | no: the windows ask |

## 11. The log of a profile

`~/.local/state/familiar/familiar-<profile>.log`: always named after the profile, so the work on one project never
shows up in the log of another.

```text
2026-12-06T18:02:11+01:00 INFO start: familiar 0.0.3, run, profile lab (chosen by project folder)
2026-12-06T18:02:11+01:00 INFO project configuration: familiar.toml
2026-12-06T18:02:14+01:00 INFO configuration trusted: familiar.toml
2026-12-06T18:02:14+01:00 INFO run: build big (1 step)
2026-12-06T18:03:40+01:00 INFO run: build big: done
2026-12-06T18:03:40+01:00 INFO end: run, exit code 0
```

- **What goes in:** what familiar did: the command, the profile, the result, warnings and your decisions.
- **What does not:** the output of the programs familiar runs (for it: `--save`); secrets (passwords, keys,
  tokens) never.
- **Boards** by their names in the collection; a board not in it as e.g. `unknown board on /dev/ttyACM0
  (Espressif)`.
- **Identifiers** (paths with your user name, serial numbers, MAC addresses): only with
  `--debug`, as `DEBUG` lines, easy to find and remove before you share a log. Without `--debug` a failed command
  is logged with the kind of the error only (e.g. `UsageError`), because the message may hold a path.
- **The TUI** writes what it starts (`tui: run flash hello_world on xiao-1`, `tui: monitor xiao-1`), a switch of
  the profile (`tui: profile switched to lab`, in the log of both profiles), and `board id shown on screen: NAME`
  without the identifier.
- **A pipeline** writes its start, every step with how it ended (`pipeline check: step 2 of 3, test: ok`), and its end.
  **A script** writes its name and how many arguments it got, never the arguments: `script: hi.py (0 arguments)`.
- **A monitor** that waits for its board writes when the board went away and came back.
- **Notes** of boards never: only `board note changed: NAME`. What a role means neither: only
  `role added: NAME`.
- Rotation by size: `[log] max_kib` and `backups` in the user configuration.

## 12. Exit codes and JSON output

| Code | Meaning |
|---|---|
| 0 | done |
| 1 | the command failed: e.g. a step of `familiar run` or of a pipeline ended with an error, the file was not trusted, or the board of a monitor went away |
| 2 | wrong arguments, an unknown profile, command or board, or an answer needed without a terminal (`--yes`) |
| 3 | a configuration file is missing, invalid or of a newer format |
| 4 | stopped after the time of `--duration`; a step of a pipeline took longer than its `duration` |
| 130 | stopped with Ctrl+C (as in a shell) |

Error messages go to stderr as one line starting with `familiar:`.

`--json` prints the result as JSON on stdout, e.g. `familiar --json config check`:

```json
{
  "profile": "lab",
  "chosen_by": "project folder",
  "profile_file": "/home/you/.config/familiar/profiles/lab.toml",
  "user_config": null,
  "mode": "cli",
  "project_config": "/home/you/src/my-project/familiar.toml",
  "project_trusted": true,
  "pipelines_config": "/home/you/src/my-project/pipelines.toml",
  "pipelines_trusted": true,
  "paths": {
    "builds": {"path": "/home/you/src/my-project/build", "from": "default"},
    "scripts": {"path": "/home/you/src/my-project/scripts", "from": "project"}
  },
  "user_paths": {
    "save": {"path": "/home/you/.local/share/familiar", "from": "default"},
    "history": {"path": "/home/you/.local/share/familiar", "from": "default"}
  }
}
```

- `null` means that there is nothing, e.g. no file, or a project without pipelines (`pipelines_config`).
- With `--json` the output of the programs goes to stderr, so stdout has only the result. Error messages are not JSON:
  look at the exit code.
- The times in the results are in UTC (`2026-12-15T12:50:41+00:00`); the lists for people show the time of the computer.
- `board list` gives a row for every board. `port` is the one for the monitor, or the first when that is not known; for
  a board without a serial port it is its place, `usb:3-6.2`. `ports` are all its serial ports, each with `port`,
  `interface` (its number), `name`, `monitor` and `in_use`. `links` are its linked devices (`name`, `connected`), and
  `main_connected` says whether its main USB device is there.
- `command create` gives the `text` of the entry, whether it was `written`, and the `warnings`.
- `pipeline run` gives a row for every step and board: `status` is `ok`, `failed`, `stopped`, `interrupted`,
  `disconnected` or `not run`, `saved` is the file of its output. The steps of a group have the same `number`. `inner`
  has the steps of a pipeline that a step has run, else it is `null`.
- In `pipeline list` a group is one text: `flash hub + flash node`.
- In `pipeline history` every run has its `run`, and `parent` is the run it was a step of.

## 13. Common problems

| Message | What to do |
|---|---|
| `error: externally-managed-environment` while installing | Install inside a virtual environment ([install](#2-install)). |
| `familiar: command not found` | Activate the virtual environment, or use its full path (`~/src/.venv/bin/familiar`). |
| `no profile 'x' (--profile)` | See `familiar profile list`; create it with `familiar profile create x`. |
| `no profile 'x' (FAMILIAR_PROFILE)` | The environment variable names a profile that does not exist: `unset FAMILIAR_PROFILE` or create it. |
| `not a familiar configuration` | The file has no `[familiar]` table with `format`, or `--config` points at another TOML file. |
| `format N is newer than this familiar knows` | The file was written for a newer familiar: update familiar. |
| `unrecognized arguments: --profile` | Global options go before the command ([global options](#4-global-options)). |
| `... needs your answer: run it in a terminal, or add --yes` | Run it in a terminal, or add `--yes` if you trust the file ([trust](#trust)). |
| `... is not trusted: nothing was run` | You answered no. Check the file; run again to be asked again. |
| `unknown value {x}` | The command uses a value familiar does not know, or a key of another set ([values](#8-running-commands)). |
| `step N: program not found: X` | The program is not installed, or not in `PATH` (e.g. the virtual environment is not active). |
| `the file exists already` (`--save FILE`) | Give another name; familiar never overwrites a file. |
| `the archive folder X does not exist (...)` | Make the folder, or give another: `familiar config path archive FOLDER`; `--clear`: the default. To build once without it, answer `y` ([the archive](#keeping-the-builds-the-archive)). |
| `the archive folder X cannot be written: no access` | Check its rights (`ls -ld X`), or give another folder. |
| `command 'X' cannot flash from the archive: ...` | Give it `needs` and `{file}` in its steps; `familiar archive info` lists those that can. |
| `no build in current fits 'X'` | No build of its variants in current holds its file (`latest` without `--tag` is only of current): build one, or give the ID of one in the archive (`familiar archive list --archived`). |
| `no build ID in current or in the archive` | See `familiar archive list` and `familiar archive list --archived`. |
| `--tag is for a command that keeps its build` | Give the command `archive_flash` or `archive_info`, or run it without `--tag`. |
| `--for is for a command that keeps its build` | Give the command `archive_flash` or `archive_info`, or run it without `--for`. |
| `command 'X' works on a board: its build is of the board it runs on; give that one with --board` | `--for` is for a command that works on no board; this one takes the board with `--board`. |
| `give the tools, or --clear` | `familiar board tools NAME TOOL...`, or `--clear` to take its tools away ([tools](#which-commands-fit-a-board-tools)). |
| `tools is for a command with board = true` | Tools are what a command needs on a board: give it `board = true`, or take `tools` away. |
| `{SET.programmer}: programmer of a variant is for familiar, not a value of the steps` | `programmer` says what the build is flashed with; put what the steps need in another key, e.g. `device`. |
| `This board uses X; C needs Y.`, `The variant V is flashed with X; C uses Y.` | A warning, not an error: answer `y` if you know better. Else give the board its tools (`familiar board tools`) or take the command that fits; in the TUI it is the one that is not greyed. |
| `no board 'x' in the collection; see: familiar board list` | Give `--for` the name of a board of your collection. |
| `The build X is for R, the board B is ...` (`--for`) | Only a warning, you decide. To give the board the role: `familiar board role B R`. |
| `WARNING: the copy takes X MiB, the disk of the archive has Y GiB free: it may stop half way` | Make space on the disk, or keep the archive on another one: `familiar config path archive FOLDER`. |
| `a tag cannot hold a control character (U+…)` | Write the tag without it. |
| `WARNING: the tag 'X' is not a name git takes for a tag (...)` | Only a warning. If the tag is to become a git tag, change it: `familiar archive tag ID TAG`. |
| `no build tagged T in current or in the archive fits 'X'` | See `familiar archive list --tag T`, and with `--archived`. |
| `[archive]: keep is a list of patterns of tags` | Write it as a list: `keep = ["v?.?.?"]`. |
| `ID: not kept in the archive for good (...)` | The build is still in current, and the reason is in the message. When that is fixed, copy it with `familiar archive add ID`. |
| `WARNING: ID is not in the archive: it goes for good` | Keep it first: `familiar archive add ID`, then remove it. |
| `WARNING: ID is the last copy (it is not in current)` | Say `n` unless you want it gone for good. |
| `not copied to the archive: ID (...)`, `not removed from ...: ID (...)` | The reason is in the brackets, e.g. a full disk or no access; the others were done. |
| `WARNING: ID: NAME in current is not the file that was kept` | The copy in current was changed or damaged after the build: say `y` only if you changed it yourself. |
| `several builds fit (a, b): give the variant` | Add the variant: `familiar archive flash latest X a`. |
| `build ID has no NAME (its files: ...)` | That build has no copy of the file of `needs`: check `archive_flash` of the command that builds. |
| `WARNING: NAME in the archive is not the file that was kept` | The copy was changed or damaged after the build: flash another build, or say `y` if you changed it yourself. |
| `no board type for USB 303a:1001` | Write a type for these USB IDs in `~/.config/familiar/board-types.toml` ([board types](#board-types)). |
| `lsusb` shows the board, `familiar board list` does not | A board without a serial port needs a type with `serial_port = false` ([board types](#board-types)). When `lsusb` does not show it either: a cable only for charging has no data lines. |
| `... has several ports and none is set for the monitor` | `familiar board port NAME PORT --monitor`, or `--port` for one run ([several ports](#several-ports-two-cables-no-port)). |
| `port ... set for the monitor, is not there now` | A cable of the board is out; another port, this time: `--port`. |
| `... has no serial port` | The board has no monitor, and no `{port}` for a command: use `{probe}`. |
| `the main USB device of ... is not connected` | `{probe}` is the number of the programmer on the main device of the board: connect this cable. |
| A board is in the list after its socket in a USB hub was switched off | Some hubs turn off only the power, not the data lines, and a board with a second cable stays on: take the cable out. |
| `DP initialisation failed` (OpenOCD, STM32) | The running program makes connecting fail: hold the processor in reset meanwhile, as `flash-stlink` of [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) does (`reset_config srst_only srst_nogate connect_assert_srst`). |
| A flash with JLinkExe ends `ok`, but the board has the old firmware | Without `ExitOnError 1` in its script JLinkExe ends with 0 also when a step fails: put it first, as in [without west](#flashing-without-west-j-link-and-openocd). |
| `Failed to read memory` at the end of a flash (OpenOCD, STM32) | Seen on an STM32F429I-DISCO after a flash that worked: look at the exit code, 0 is a success. |
| `... in the command needs a shell` (New command) | Put the character in single quotes, or write the command in the file, with `shell = true` ([adding a command](#adding-a-command)). |
| `this name is used twice; nothing was written` | The project has a command with this name: give another one, or change that one in the file. |
| `several unknown boards connected: give --port` | Choose the board with `--port` (`familiar board list` shows the ports), or give it by `--id`. |
| `does not present itself` | Read its identifier and give it with `--id` ([adding boards](#adding-boards)). |
| `type 'x' is defined in ... too` | The same type name in your board types and in the project: rename yours. |
| `no role 'x' (roles: ...); add it: familiar role add x` | Roles are defined: choose one of them, or define this one ([roles](#roles)). |
| `board 'x' has no role: give it a role first` | An extra role needs a role: `familiar board role x ROLE` first. |
| `board 'x' has extra roles (...): remove them first` | `familiar board role x --remove-extra ROLE` for each, then `--clear`. |
| `role 'x' is used by: ...` | Take the role away from these boards first, then remove it. |
| `x is a role of familiar.toml` | The roles of the project change in its file, not with `familiar role`. |
| `--extra goes with --role` | `--extra` adds the boards with an extra role to `--role ROLE`. |
| `boards with x as an extra role are chosen with --extra` | No board has x as its role; add `--extra` to take one with x as an extra role. |
| `no connected board fits (...)` | No connected board has this name or role: see `familiar board list`. |
| `Which board? needs your answer` | Several boards fit, or the board does not present itself: give `--board` or `--port`. |
| `port ... is in use by ... close it first` | Close the program that uses the port (e.g. another monitor), then run again. |
| `... does not exist; make it with: ...` | The file the command needs is missing: run the command the hint names. |
| `nothing ready for 'x'` | No variant of the command has its `needs` file yet: build one first. |
| `output ... must be a folder inside workdir or builds` | Fix `output` in the project configuration: familiar removes only folders inside these two. |
| `--path X: give it as NAME=DIR` | Give the name of the path too, e.g. `--path logs=/media/card` ([paths](#paths)). |
| `invalid path name 'x'` | Lowercase letters, digits and `_`, not a name of another value such as `workdir` or `port`. |
| `takes no arguments after --` | The command has no `args = true`, or the familiar command takes no arguments ([arguments](#arguments-after---)). |
| `no scripts folder` | Give the path `scripts` in `[paths]` of the project or the profile, or `--path scripts=DIR` ([scripts](#scripts)). |
| `... is not executable: chmod +x it, or name it .py or .sh` | Make the script executable, or give it the suffix of its language. |
| `--reset: board type 'x' has no reset` | Add `reset` to the board type ([board types](#board-types)), or run the monitor without `--reset`. |
| `the reset of ... failed: the monitor was not started` | The `reset` command of the board type failed: run it by hand to see why. |
| `the TUI needs Textual, which is not installed` | `pip install -e "ImpFamiliar[tui]"` ([install](#2-install)), or `mode = "cli"` in the user configuration. |
| `[familiar] mode must be "cli" or "tui"` | Fix `mode` in `~/.config/familiar/config.toml`. |
| `[tui] boards_refresh must be a time of at least 1s` | Give a time like `2s` or `1m`. |
| `[tui] outputs must be "main" ... or "tabs" ...` | Fix `outputs` in `[tui]` of `~/.config/familiar/config.toml`, or choose View → Outputs in tabs, or in Main. |
| `[tui] views_in_tab is a list of the views that open in a tab of their own: ...` | Only `"builds"`, `"history"` and `"library"`, e.g. `views_in_tab = ["builds"]`. |
| `[tui] theme 'x' is not a theme of this Textual: the default one` | A typing error, or a theme of another version of Textual: choose one with Theme in the palette (`Ctrl+P`), or take the key away. |
| `port ... is in use here by ...: wait until it ends` | Another action of this TUI uses the port (e.g. a flash): wait until it ends, or stop it (`s`). |
| `... is running: wait until it ends` | The same action runs already in this TUI: one at a time. |
| `group must be a name` | Letters, digits, `-` and `_`, e.g. `group = "checks"` ([groups](#groups)). |
| `a note is one line of text` / `a note has at most 200 characters` | One line, without tabs or new lines, at most 200 characters ([notes](#notes)). |
| `... no such folder` (`profile path`, `config path`) | Make the folder first, or give the right one. |
| `no project configuration: familiar.toml here or above, ...` | Go to the folder of the project, or make a file: `familiar config init` ([quick start](#1-quick-start)). |
| `... is there already: nothing was changed` (`config init`) | The folder has a `familiar.toml`: familiar never writes over it. |
| `... names no file of pipelines` | Add `pipelines = "pipelines.toml"` to `[project]`, or make the first one with `familiar pipeline create` ([pipelines](#pipelines)). |
| `... is there, but familiar.toml does not name it` | Add `pipelines = "pipelines.toml"` to `[project]`. |
| `pipeline x did not start: ...` | The reason follows, with its step. The whole list: `familiar pipeline run x --dry-run`. |
| `no connected board with the role x` | Connect a board with this role, or give it one: `familiar board role NAME x`. A board with it as an extra role counts only with `extra = true` in the step. |
| `duration is required: the step never ends by itself` | Give the step a `duration`, or put it last. |
| `unknown key 'x' for a step with ...` | This kind of step does not take the key; the message lists the ones it takes ([pipelines](#pipelines)). |
| `not a step: ...` (`pipeline create`) | Write the step as in the file, in single quotes: `--step '{ run = "build" }'`. |
| `'x' is like that already; nothing was written` (`command edit`, `pipeline edit`) | What you gave is what the file has: nothing to change. |
| `command 'x' has several steps: change them in familiar.toml yourself; nothing was written` | `-- COMMAND` changes only a command with one `run`, without a shell (a command with a shell: `has a shell`); its other keys change with the options. |
| `warning: pipeline x runs it: until you change that step in pipelines.toml, familiar refuses the project` | Only a warning. After your yes, change or take away that step in the file of the pipelines. |
| `warning: its comments in the lines that change go: ...` | Only a warning: say `y` if they may go, or change the lines in the file yourself. |
| `board x is not connected any more` | The board did not come back within 10 seconds after the step before: check the cable, and run again. |
| `... cannot be asked while other boards work` | Something took a port while steps worked at once: close it, and run the pipeline again. |
| `monitor: ... did not come back within 10s` | The board was away longer than the time of `--reconnect`, or of `[monitor] reconnect`. |
| `[monitor] reconnect must be a time like 10s or 5m` | Fix it in `~/.config/familiar/config.toml`; for no limit take the line away. |
| `[save] folder must be a full path or start with ~` | The same for `[history] folder`: e.g. `folder = "~/logs/familiar"`. |
| `written in a way familiar does not change` | The line in the file is written in an unusual way: write there yourself what the message says. |
| `several scripts are named 'x': ...; give the whole name` | Two folders have it: `familiar script run FOLDER/x` ([scripts](#scripts)). |
| `step N: cannot be started: ...` | The program is there but cannot run, e.g. it has no right to (`chmod +x`), or a script has no `#!` line. |

## 14. Tests

```sh
cd ImpFamiliar
python -m pytest
```

The tests of the TUI need the extra `[tui]` (`pip install -e "ImpFamiliar[dev,tui]"`); without Textual they are
skipped. Every run measures coverage too (`pytest-cov`, from `[dev]`) and prints the lines without a test. There is no
threshold: a covered line is not a checked result. HTML report: `python -m pytest --cov-report=html` (folder
`htmlcov/`). The tests run in a temporary home folder each, so they never touch your own configuration and logs.

## 15. The documentation site

The English documentation can also be read as a site, with a search and a description of the code. It is made from
the same `.md` files and from the source, with [Sphinx](https://www.sphinx-doc.org/) (BSD):

```sh
cd ImpFamiliar
pip install -e ".[tui,docs]"          # [docs]: Sphinx, MyST-Parser and Furo
sphinx-build -W doc build/site        # -W: a warning, e.g. a wrong link, is an error
```

Then open `build/site/index.html`. A new module goes on one of the pages `doc/code-*.md`; a test checks it.
