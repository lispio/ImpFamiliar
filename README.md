# ImpFamiliar

*[Wersja polska](README.pl.md)*

**Build, flash and monitor the boards of your project from one place: the command line (CLI) or a window (TUI) in
your terminal.**
ImpFamiliar does not replace your tools (west, your scripts, …); it runs them, as your configuration says.

![The TUI of ImpFamiliar: two boards busy with their monitors, the commands of the project in their groups, and
four tiles: a finished flash and a running monitor for each board](doc/media/tui.svg)

<video src="https://github.com/user-attachments/assets/33b74c88-1084-4611-b569-2c5e2f8d9fdf" controls width="100%"></video>

<div align="center">

[ImpFamiliar showcase](https://github.com/user-attachments/assets/33b74c88-1084-4611-b569-2c5e2f8d9fdf)

</div>

## Why

With one board on the desk, a terminal is enough. With three there is a window for each monitor, a flash that fails
because a monitor holds the port, and the question which board is on `/dev/ttyACM1` today. familiar knows your boards by
name, keeps the commands of the project in one file, and lets you see everything that runs at once. A flash, a
restart, anything that stops what runs on a board waits for **your yes**.

## How it looks

### Boards have names and roles

You name a board once; familiar recognises it in any USB socket when it presents itself over USB. Its role says what it
is for in this project:

```text
$ familiar board list
/dev/ttyACM0: xiao-1 (xiao-esp32c6, role sample)
/dev/ttyACM1: xiao-2 (xiao-esp32c6, role spare)
```

### The commands of the project are in one file

A part of `familiar.toml`: your own command, with the port and the variant filled in by familiar.

```toml
[[variants.sample]]
name = "blinky"
path = "samples/basic/blinky"
role = "spare"

[[commands]]
name = "flash"
variant = "sample"
board = true
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["west", "flash", "-d", "{builds}/{sample.name}", "--esp-device", "{port}"]
```

You give a role, not a port, and nothing happens to the board without your yes:

```text
$ familiar run flash blinky --role spare
familiar: xiao-2 (role spare): The board restarts with the new firmware: what runs on it stops.
familiar: flash blinky on xiao-2 (role spare)? [y/N]
```

### A pipeline does the whole round

Build, flash and watch the start under one name, on every connected board with the right role. familiar asks once,
before the first step, and sums up at the end:

```toml
[[pipelines]]
name = "check"
steps = [
    { run = "build", variant = "blinky" },
    { run = "flash", variant = "blinky", role = "spare" },
    { monitor = true, role = "spare", duration = "20s", save = true },
]
```

```text
$ familiar pipeline run check
...
pipeline check: ok, 41s
  1. build blinky          ok  12s
  2. flash blinky  xiao-2  ok   9s
  3. monitor       xiao-2  ok  20s
```

The same boards, commands and pipelines are in the TUI (`familiar tui`), where several things run side by side.

## What it does

- **Many boards at once:** monitors, builds and flashing next to each other, in tiles and tabs of the TUI.
- **Pipelines:** steps one after another or at once, with a history of how each run ended.
- **Builds kept:** the files to flash and what a build was made from, with a tag if you like; the last ones in
  current, those you keep for good in the archive, and one of them flashed again later, also from the TUI.
- **Boards it knows:** a name, a role in each project, extra roles and a note of your own; a board with several ports,
  two cables or no serial port is still one board.
- **A monitor that waits:** it can go on when the board is back, in the same file.
- **What is what:** the card of the project, the library of boards and modules, the history of each board.
- **Nothing interrupts a board without your yes:** a flash, a restart, reading the identifier.
- **Trust:** the commands of a project run only after you trust its file, and again after each change of it.
- **Logs without secrets:** no passwords or keys; paths and identifiers only with `--debug`.
- **Your tools, not replacements:** west, Twister, your scripts; `--dry-run` shows what would run.

## Quick start

Linux, Python 3.12+, inside a virtual environment:

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[tui]"
familiar profile create lab --project ~/src/my-project   # a profile, chosen by itself in that folder
cd ~/src/my-project
familiar config init                                     # a first familiar.toml, with examples
familiar run                                             # the commands of the project
familiar run hello                                       # run one: the first time it asks whether to trust the file
familiar tui                                             # the same in a window
```

An example configuration, for the Zephyr samples on a Seeed XIAO ESP32-C6:
[examples/zephyr-samples](examples/zephyr-samples/familiar.toml). With ESP32, Nordic and STM32 boards in one project:
[examples/zephyr-boards](examples/zephyr-boards/familiar.toml).

## Where to go next

| I want to… | In the guide |
|---|---|
| start from nothing, step by step | [Quick start](doc/getting-started.md#1-quick-start) |
| write the commands of my project | [Running commands](doc/getting-started.md#8-running-commands) |
| know which configuration file is for what | [Configuration files](doc/getting-started.md#7-configuration-files) |
| add a board, give it a role | [Boards](doc/getting-started.md#9-boards) |
| watch a board and save what it writes | [The monitor](doc/getting-started.md#the-monitor) |
| test, build and flash with one command | [Pipelines](doc/getting-started.md#pipelines) |
| keep a build and flash it again later | [Keeping the builds](doc/getting-started.md#keeping-the-builds-the-archive) |
| work in a window, learn the keys | [The TUI](doc/getting-started.md#10-the-tui) |
| use familiar in my own scripts | [Exit codes and JSON output](doc/getting-started.md#12-exit-codes-and-json-output) |
| solve a problem | [Common problems](doc/getting-started.md#13-common-problems) |

Every command, option and file: [the whole guide](doc/getting-started.md).

## Safety

- **A project configuration is code.** familiar shows its commands and asks whether you trust the file; after a change
  (e.g. `git pull`) it asks again. No shell, unless a command asks for one.
- **Your decisions are in the log:** a restart you agreed to does not look like a failure later.
- **The log has no secrets:** no passwords or keys, and no paths, serial numbers or MAC addresses without `--debug`.
  What a board writes is saved as it is, when you ask for it with `--save`.

## Status

0.0.3, released 2026-12-10: the command line and the TUI, with roles of your own and extra roles of a board, and
Twister in the example ([changelog](CHANGELOG.md)). Linux only. The boards it
has been checked with: [tested boards](doc/tested-boards.md).

## License

[Apache-2.0](LICENSE).
