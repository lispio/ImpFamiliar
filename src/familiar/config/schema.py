# SPDX-License-Identifier: Apache-2.0
"""What each kind of configuration file may hold: the format, the tables and keys with the type of every value."""

import re

FORMAT = 1
FORMAT_TEXT = f"v{FORMAT}"
PROJECT_FILE = "familiar.toml"
NAME = re.compile(r"[A-Za-z0-9_-]+")  # of a profile, a board, a role, a command, ...

# The tables and keys each kind of file may have, with the type of every value.
SCHEMAS = {
    "user": {
        "familiar": {"format": str, "default_profile": str, "mode": str},
        "log": {"max_kib": int, "backups": int},
        "save": {"warn_after": str, "folder": str},
        "history": {"folder": str},
        "archive": {"folder": str},
        "monitor": {"reconnect": str},
        "tui": {"boards_refresh": str, "outputs": str, "views_in_tab": list, "theme": str},
    },
    "profile": {
        "familiar": {"format": str},
        "profile": {"project": str, "config": str},
        "paths": None,  # checked by familiar.config.profiles and familiar.project
        "roles": None,  # checked by familiar.config.profiles
        "extra_roles": None,  # checked by familiar.config.profiles
        "defined_roles": None,  # checked by familiar.config.profiles
    },
    # Only the tables here; what is in them is checked by familiar.project, familiar.boards and familiar.project.card.
    "project": {
        "familiar": {"format": str},
        "project": None,
        "paths": None,
        "variants": None,
        "commands": None,
        "types": None,
        "roles": None,
        "docs": None,
        "devices": None,
        "archive": None,
    },
    "pipelines": {
        "familiar": {"format": str},
        "project": {"name": str},
        "pipelines": None,  # checked by familiar.project.pipeline
    },
    "board-types": {
        "familiar": {"format": str},
        "types": None,
    },
    "boards": {
        "familiar": {"format": str},
        "boards": None,
    },
}

# A table in the wrong file: where it belongs.
ELSEWHERE = {("project", "pipelines"): 'the pipelines are in a file of their own, named in [project]: '
                                       'pipelines = "pipelines.toml"'}
