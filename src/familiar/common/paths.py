# SPDX-License-Identifier: Apache-2.0
"""Where familiar keeps its files (XDG base directories).

    config_dir()  $XDG_CONFIG_HOME/familiar   (default ~/.config/familiar): config.toml, boards.toml,
                                              board-types.toml, profiles/, trust/
    state_dir()   $XDG_STATE_HOME/familiar    (default ~/.local/state/familiar): the logs of the profiles, the
                                              scripts run last
    data_dir()    $XDG_DATA_HOME/familiar     (default ~/.local/share/familiar): saved output, per profile; the
                                              histories of the boards and of the pipelines ([save] and [history]
                                              folder in config.toml: elsewhere)
"""

import os
import shutil
from pathlib import Path


def _xdg(variable, default):
    value = os.environ.get(variable)
    if value and os.path.isabs(value):
        return Path(value)
    return Path.home() / default


def config_dir():
    return _xdg("XDG_CONFIG_HOME", ".config") / "familiar"


def state_dir():
    return _xdg("XDG_STATE_HOME", ".local/state") / "familiar"


def data_dir():
    return _xdg("XDG_DATA_HOME", ".local/share") / "familiar"


def private_dir(path):
    """Make a directory readable only by its owner (when it is created; an existing one is left as it is)."""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def write_private(path, text):
    """Write a file, whole. A new one is readable only by its owner; one that is there keeps its rights."""
    private_dir(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def free(path):
    """Free bytes on the disk of path, or of the nearest folder above it that is there (a folder made later); None
    when it cannot be read."""
    for folder in (Path(path), *Path(path).parents):
        if folder.is_dir():
            try:
                return shutil.disk_usage(folder).free
            except OSError:
                return None
    return None


def size(path):
    """Bytes of a file or a folder, links not followed; 0 when it is not there or cannot be read."""
    if path.is_symlink() or not path.is_dir():
        try:
            return path.lstat().st_size
        except OSError:
            return 0
    total = 0
    for folder, _, files in os.walk(path):  # does not follow links
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return total
