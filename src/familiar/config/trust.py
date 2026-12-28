# SPDX-License-Identifier: Apache-2.0
"""Trust in project configuration files.

A project configuration says which programs familiar runs, so it is code; so does the file of its pipelines, which is
trusted on its own. Before familiar runs something from a file for the first time, or after the file has changed, it
shows the commands (or the pipelines) the file defines and asks the user whether to trust it
(familiar.actions.act_config.ensure_trusted). The answer is kept per profile, with the SHA-256 of the file:
~/.config/familiar/trust/<profile>.json. Any change of the file (e.g. after git pull) asks again.
"""

import hashlib
import json
from pathlib import Path

from ..common import paths


def _file(profile):
    return paths.config_dir() / "trust" / f"{profile}.json"


def _read(profile):
    """{path of a file: its SHA-256}. A damaged file trusts nothing: familiar asks again, and the answer replaces it."""
    try:
        data = json.loads(_file(profile).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):  # ValueError: not JSON, or not text
        return {}
    return data if isinstance(data, dict) else {}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def is_trusted(profile, path):
    path = Path(path).resolve()
    return _read(profile).get(str(path)) == digest(path)


def trust(profile, path):
    path = Path(path).resolve()
    data = _read(profile)
    data[str(path)] = digest(path)
    paths.write_private(_file(profile), json.dumps(data, indent=2, sort_keys=True) + "\n")
