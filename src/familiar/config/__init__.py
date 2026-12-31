# SPDX-License-Identifier: Apache-2.0
"""Configuration files: the user's, the profiles' and the project's.

Every file is TOML and starts with

    [familiar]
    format = "v1"

A file without it is refused, so another TOML file (e.g. pyproject.toml) is never taken for a configuration.
The format is one number: v1, v2, ... A new number is an incompatible change. A format newer than this familiar
knows is refused: the file is left as it is, familiar has to be updated.
Unknown tables and keys are errors, reported with the file and, where it can be found, the line.

    user     ~/.config/familiar/config.toml            general settings (optional)
    profile  ~/.config/familiar/profiles/<name>.toml   one profile (familiar.config.profiles)
    project  any name, by default familiar.toml        what a project defines (familiar.project)
    pipelines  the file pipelines in [project] names   the pipelines of a project (familiar.project.pipeline)
    board-types  ~/.config/familiar/board-types.toml   the user's board types (familiar.boards)
    boards   ~/.config/familiar/boards.toml            the collection of boards (familiar.boards)

The modules: schema (what each kind of file may hold), reading (a file read and checked), writing (one value
changed, one entry added), validate (the checks of the lists in a file), profiles, starter (a new project
configuration) and trust.
"""
