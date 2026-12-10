# ImpFamiliar

*[Wersja polska](README.pl.md)*

A local, configurable interface over the tools of your lab: one place for builds, boards, flashing and logs, for
any project and any boards. ImpFamiliar does not replace your tools (west, your scripts, …); it runs them, as your
configuration says, from the command line or from a window.

![The TUI of ImpFamiliar: two boards busy with their monitors, the commands of the project in their groups, and
four tiles: a finished flash and a running monitor for each board](doc/media/tui.svg)

## What it does

- **One place for the work on your boards.** Builds, flashing and monitors of many boards, with the commands of
  your project, from the command line or the TUI; in the TUI several at once, e.g. a monitor on each board while a
  build runs.
- **Boards it knows by themselves.** A board that presents itself over USB is recognised in any USB socket; you
  give it a name, a role in each project (and extra roles, for the odd job) and a note. A board that does not
  present itself is added with its identifier.
- **Nothing interrupts a board without your yes.** A flash, a restart or reading the identifier says first what
  happens and asks; your decision goes to the log, so a restart never looks like a failure later.
- **A project configuration is code.** Its commands run only after you trust the file, and familiar asks again
  when the file changes (e.g. after `git pull`). No shell, unless a command asks for one.
- **Logs without secrets.** One log per profile, without passwords and keys, and without identifiers (paths,
  serial numbers, MAC addresses) unless you ask for them with `--debug`.
- **Your tools, not replacements.** west and Twister, your scripts in any folder: familiar runs them, fills in the
  paths, ports and variants, and shows where each of them comes from.

## Quick start

Linux, Python 3.12 or newer, inside a virtual environment:

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[tui]"
familiar config check                                    # the profile and the files of this run
familiar profile create lab --project ~/src/my-project   # a profile, chosen by itself in that folder
familiar run                                             # the commands of the project (familiar.toml)
familiar tui                                             # the same in a window
```

An example configuration, for the Zephyr samples on a Seeed XIAO ESP32-C6:
[examples/zephyr-samples](examples/zephyr-samples/familiar.toml).

## Status

0.0.2, released 2026-12-09: the command line with all its basic functions and the first TUI, with groups of
commands, notes on boards and the folders of a profile ([changelog](CHANGELOG.md)). Linux only. The boards it
has been checked with: [tested boards](doc/tested-boards.md).

## Documentation

Every command, option and file, and the TUI with its keys: [getting started](doc/getting-started.md).

## License

[Apache-2.0](LICENSE).
