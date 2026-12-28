# SPDX-License-Identifier: Apache-2.0
"""The project configuration: variants, commands, board types and roles.

    [familiar]
    format = "v1"

    [project]
    workdir = ".."                     # where the commands run, relative to this file (default: its folder)

    [paths]                            # named folders, the commands use them as {builds}, {scripts}, ...
    builds = "build"                   # where builds go, relative to workdir (default: "build")
    scripts = "{project}/scripts"      # {project} and {workdir} may be used here

    [[variants.app]]                   # a set of variants named "app"; the user picks one by its name
    name = "nexus-web"
    help = "the application with the web page"
    path = "app/nexus"                 # any other keys: strings the commands use as {app.path}
    conf = "web.conf"

    [[commands]]
    name = "build"
    help = "build an application"
    variant = "app"                    # the command needs one variant of the set app
    run = ["west", "build", "{project}/{app.path}", "--", "-DEXTRA_CONF_FILE={app.conf}"]

    [[commands]]
    name = "test"
    steps = [["west", "twister", "-j", "{cpus_half}"], ["python3", "{project}/scripts/check.py"]]
    low_priority = true                # run with the lowest CPU priority (nice 19)

    [[commands]]
    name = "follow"
    run = ["tail", "-f", "{workdir}/app.log"]
    endless = true                     # it never ends by itself: --save without --duration gets a warning

    [[commands]]
    name = "flash"
    variant = "app"
    needs = "{builds}/{app.name}/zephyr/zephyr.bin"   # the file it needs: a variant without it is not offered
    run = ["west", "flash", "-d", "{builds}/{app.name}"]

A command that works on a board has board = true: familiar chooses the board (--board, --role, --port; it asks
when that is not clear) and gives its values {port}, {board} and {role} (empty for a board not in the collection), and
{probe}: the USB serial number of the board, for a tool that chooses its probe by it (west flash --dev-id {probe}). It
is an identifier: familiar shows {probe}, not the number.
interrupts = "..." says what happens to the board; familiar shows it and asks before the command runs. A variant
may say which role its build is for (role = "nexus"): flashing it on a board of another role asks first.

The output of a command (output = "{builds}/{app.name}") is the folder it makes: familiar output list shows the
ones that exist, familiar output remove removes them. An output must be inside workdir or builds (never one of
them itself), and must not hold the project folder or your home folder: else the file is not valid.

A command that builds may keep every build in the archive (familiar.archive), whatever its result:

    archive_flash = ["{builds}/{app.name}/zephyr/zephyr.hex"]      # the files to flash: files/
    archive_info = ["{builds}/{app.name}/zephyr/.config"]          # what says how it was built: config/

A command is a list of arguments (run), or several such lists run one after another (steps), stopping at the
first one that fails. No shell is involved, so a value with spaces or special characters is passed as it is.
shell = true makes run a string (and steps strings) given to /bin/sh, for what needs a shell (pipes, $(...)).

Every path may be set in the profile too ([paths], relative to workdir) and for one run (--path NAME=DIR,
relative to the current folder): --path, then the profile, then this file, then the default (builds only).

    [[commands]]
    name = "check-card"
    args = true                        # takes arguments after --: familiar run check-card -- /media/card
    default_args = ["{logs}"]          # without them (nothing after --), these
    run = ["python3", "{scripts}/check-card.py"]

The arguments after -- (or default_args) go at the end of the last step.

Values in the arguments: {project} (the folder of this file), {workdir}, the paths ({builds}, ...), {cpus} and
{cpus_half} (CPU cores, and half of them, at least 1), and the keys of the chosen variant ({app.name}, {app.path},
...). {{ and }} are a literal brace. Every value a command uses is checked when the file is read: a key missing in
one of the variants is an error then, not when the command runs.

A project may also bring board types ([[types]], as in familiar.boards) and the roles its boards may have:

    [[roles]]
    name = "nexus"
    help = "the hub"

With [[roles]], familiar board role accepts only these names; without them, any name.

Several commands, scripts and the monitor, one after another, are in a file of their own (pipelines = "pipelines.toml"
in [project]): see familiar.project.pipeline. What the project is, its devices, documents and notes (familiar project):
see familiar.project.card.

The modules: model (Project, Variant, CommandDef), loading (the file read and checked), fill (a command filled in
for one run), adding (a new command), card and pipeline.
"""
