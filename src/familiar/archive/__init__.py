# SPDX-License-Identifier: Apache-2.0
"""The archive: every build of a command with archive_flash or archive_info, kept with what it was made with.

    <archive>/<project>/<part>/builds/<role>/<variant>/<ID>/
        build.json   what was built, how and how it ended, its tag; the size and SHA-256 of the files kept
        build.log    the output of the build, every line with its time (as with --save)
        files/       copies of the files of archive_flash: what is flashed
        config/      copies of the files of archive_info: what says how it was built (.config, ...)

<project>: the name on the card of the project, else the name of its folder; <part>: current, the last builds, or
archive, the builds kept for good (copies from current, with the same ID); <role>: the role of the variant
(no-role without one); <variant>: no-variant for a command without one; <ID>: the variant and the time,
small-2026-12-28T14-02-11 (-2, -3, ... in the same second; SET.VARIANT when several sets have that variant): it
never changes and no other build of the project has it. A build is written in a folder whose name starts with a
dot and gets its own name only when it is whole, and one removed gets a name with a dot first. Of one role and
variant, current keeps the last LIMIT builds: the oldest go; their copies in archive stay. The part archive has no
limit. Every folder and file is readable only by its owner: a .config may hold the name and the password of a
network. What is in the files never goes to the log.

The modules: store (the folders, the limit of current, an entry removed, how many builds there are and their size,
what build.json says), snapshot (one build: its copies and build.json), transfer (a build copied to another part
and checked, and the copies that are not what build.json says) and tags (the tag of a build checked). The package
knows folders and files, not the project: familiar.actions.act_archive gives it the paths.
"""
