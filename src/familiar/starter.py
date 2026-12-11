# SPDX-License-Identifier: Apache-2.0
"""The text of a new project configuration (familiar config init): it works as it is, with one command; the rest are
examples commented out.

A comment starts with "# ", an example with "#" alone: without that "#" the examples are a valid configuration too
(the tests check both).
"""

import json

TEXT = '''\
# The project configuration of ImpFamiliar: what this project can do, the same for everyone who works on it. Keep it in
# the repository, and write paths relative to this file, so it works on every computer.
#
# Yours alone, so not here: your folders, the roles of your boards (familiar profile path, familiar board role: they
# are in your profile), how familiar itself works (~/.config/familiar/config.toml). Never here: passwords, PINs, keys.
#
# To use an example below, take away the # at the start of its lines. Then: familiar config check
# After every change of this file familiar shows its commands and asks whether you trust it.

[familiar]
format = "v1"   # the format of this file: leave it as it is

# --- what the project is: familiar project ------------------------------------------------------------------------

[project]
name = @NAME@
#help = "one line about the project"
#notes = "doc/notes.txt"     # a short text file with what one often looks for (its first 100 lines are shown)
#pipelines = "pipelines.toml"  # commands one after another, see the end of the commands below
#workdir = "."               # the folder the commands run in, relative to this file

# Documents: a file of the project, or an address.
#[[docs]]
#name = "Getting started"
#link = "doc/getting-started.md"

# Devices: what is built from a board and its parts. One entry for a kind of device, not for every piece of it.
#[[devices]]
#name = "sensor-node"
#help = "measures the temperature"
#group = "nodes"
#board = "the model of the board"
#parts = ["a temperature sensor"]
#wiring = "sensor-node.txt"  # the connections drawn with characters, a file in the folder wiring of [paths]

# --- folders: the commands use them as {builds}, {scripts}, ... ---------------------------------------------------

# Relative to workdir; {project} is the folder of this file. Everyone may have their own: familiar profile path.
#[paths]
#builds = "build"
#scripts = "{project}/scripts"      # its scripts are in familiar script list
#wiring = "{project}/doc/wiring"    # must be in the project

# --- commands: familiar run ---------------------------------------------------------------------------------------

# run is the program and its arguments, each in quotes. No shell is involved.
[[commands]]
name = "hello"
help = "writes one line: a check that commands run"
run = ["echo", "Hello from familiar"]

# What a command is run for: familiar run build small. Any other key is yours: {app.path}.
#[[variants.app]]
#name = "small"
#help = "the small application"
#path = "app/small"
#role = "node"               # the role of the boards it is for

#[[commands]]
#name = "build"
#group = "build"             # the section it is shown in
#help = "build an application"
#variant = "app"             # it needs one of [[variants.app]]
#output = "{builds}/{app.name}"
#run = ["make", "-C", "{project}/{app.path}", "OUT={builds}/{app.name}"]

# A command for a board: familiar chooses the board, warns and asks first.
#[[commands]]
#name = "flash"
#group = "board"
#help = "write a built application to a board"
#variant = "app"
#needs = "{builds}/{app.name}/firmware.bin"
#board = true
#interrupts = "The board restarts with the new firmware."
#run = ["esptool", "--port", "{port}", "write-flash", "0x0", "{builds}/{app.name}/firmware.bin"]

# Several of them under one name, one after another, to the first that fails: pipelines. They are in a file of their
# own, named in [project] above. A step is a command (run), a script of the scripts folders (script), or the monitor of
# a board. The whole file pipelines.toml, for the examples of this one:
#
#     [familiar]
#     format = "v1"
#
#     [project]
#     name = @NAME@
#
#     [[pipelines]]
#     name = "check"
#     help = "build, write to the boards with the role node, watch them start"
#     steps = [
#         { run = "build", variant = "small" },
#         { run = "flash", variant = "small", role = "node" },
#         { monitor = true, role = "node", reset = true, duration = "20s", save = true },
#     ]
#
# Then: familiar pipeline run check --dry-run, and without --dry-run to run it.

# --- boards -------------------------------------------------------------------------------------------------------

# How a board is recognised: lsusb shows its vid:pid.
#[[types]]
#name = "esp32c6-usb"
#help = "ESP32-C6, built-in USB"
#vid = "303a"
#pid = "1001"
#id = "usb-serial"           # its USB serial number tells it from others; "ask" for a board without one
#reset = "rts"

# The roles a board may have in this project. Who has which role is in everyone's own profile.
#[[roles]]
#name = "node"
#help = "a board with a sensor"
'''


def text(name):
    """The file for a project of this name."""
    if not name.strip() or not name.isprintable():  # the name of the folder "/", or one that cannot be shown
        name = "my project"
    return TEXT.replace("@NAME@", json.dumps(name, ensure_ascii=False))  # a JSON string is a valid TOML one
