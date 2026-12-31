# SPDX-License-Identifier: Apache-2.0
"""The command line, built from the descriptions of the commands.

    familiar [--config FILE] [--profile NAME] [--path NAME=DIR] [--json] [--debug] COMMAND ...

Without a COMMAND: the help, or the TUI with mode = "tui" in config.toml.

The modules: main (the parser and the run of one command: the entry point familiar), spec (how a command is
described) and commands (every command, with its handler).
"""
