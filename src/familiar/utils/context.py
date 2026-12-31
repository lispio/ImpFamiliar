# SPDX-License-Identifier: Apache-2.0
"""What one run of familiar works with: the profile, the configuration files, the log and the output mode."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from ..project import loading, model
from ..common import log, paths, runner, ui
from ..common.errors import ConfigError, UsageError
from ..config import profiles, reading, schema

USER_FILE = "config.toml"
WARN_AFTER = "24h"
BOARDS_REFRESH = "2s"
MODES = ("cli", "tui")  # what a bare `familiar` opens; the first is the default
OUTPUTS = ("main", "tabs")  # [tui] outputs: where the TUI puts a new output; the first is the default
VIEWS = ("builds", "history", "library")  # [tui] views_in_tab: the views of the TUI that may open in a tab of their own


@dataclass(frozen=True)
class Options:
    """What one run is opened with, from the command line or from a view of the TUI."""

    profile: str | None = None  # --profile; None: chosen as familiar.config.profiles says
    config: str | None = None  # --config FILE
    path_flags: list | None = None  # --path NAME=DIR, as given
    debug: bool = False  # --debug: identifiers in the log


@dataclass
class Context:
    """What every action gets (open_context). The TUI gives each action a copy with a Ui of its own."""

    profile: str
    chosen_by: str
    profile_data: dict
    user: dict
    user_path: Path | None  # None: no config.toml, the defaults are used
    project: model.Project | None
    project_path: Path | None  # None: no project configuration
    log: object
    json: bool  # the CLI's --json: results as JSON
    debug: bool
    warn_after: int | None = None  # seconds; a save that may be longer gets a warning; None: no warning
    save_folder: Path | None = None  # [save] folder: where a save without a file goes; None: the data folder
    history_folder: Path | None = None  # [history] folder: where the history of the boards is; None: the data folder
    flag_paths: dict = None  # --path NAME=DIR of this run, as given
    cwd: Path = None
    ui: object = field(default_factory=ui.TerminalUi)  # questions, notices, output, stop
    mode: str = MODES[0]  # [familiar] mode of the user configuration
    reconnect: str = ""  # [monitor] reconnect: how long a monitor that connects again waits, e.g. "10s"; "": no limit
    boards_refresh: float = 2  # seconds: how often the TUI reads the boards again ([tui] boards_refresh)
    archive_folder: Path | None = None  # [archive] folder: where the builds are kept; None: the default one
    outputs: str = OUTPUTS[0]  # [tui] outputs: a new output in Main, or in a tab of its own (one for each command)
    views_in_tab: tuple = ()  # [tui] views_in_tab: the views that open in a tab of their own, not in a window
    theme: str | None = None  # [tui] theme: the colour theme of the TUI (one of Textual); None: its default

    def emit(self, data, text):
        """Print the result: text for a person, or JSON with --json."""
        print(json.dumps(data, indent=2) if self.json else text)


def user_file():
    return paths.config_dir() / USER_FILE


def _user_config():
    path = user_file()
    if not path.is_file():
        return {"familiar": {"format": schema.FORMAT_TEXT}}, None
    return reading.load(path, "user"), path


def _project_path(flag, profile_data, cwd):
    """--config, else the file named in the profile, else the nearest familiar.toml (None if there is none)."""
    if flag:
        path = Path(flag).expanduser()
        if not path.is_file():
            raise ConfigError(f"{path}: no such file (--config)")
        return path
    named = profile_data.get("profile", {}).get("config")
    if named:
        path = Path(named)
        if not path.is_file():
            raise ConfigError(f"{path}: no such file (config in the profile)")
        return path
    return reading.find_project_file(cwd)


def _mode(user, user_path):
    mode = user.get("familiar", {}).get("mode", MODES[0])
    if mode not in MODES:
        raise ConfigError(f'{user_path}: [familiar] mode must be "cli" or "tui"')
    return mode


def user_mode():
    """(mode, the user configuration file or None): what a bare `familiar` opens, before a run is opened."""
    user, user_path = _user_config()
    return _mode(user, user_path), user_path


def _log_settings(user, user_path):
    settings = user.get("log", {})
    max_kib = settings.get("max_kib", log.MAX_KIB)
    backups = settings.get("backups", log.BACKUPS)
    if max_kib < 1 or backups < 0:
        raise ConfigError(f"{user_path}: [log] max_kib must be at least 1 and backups at least 0")
    return max_kib, backups


def _warn_after(user, user_path):
    text = user.get("save", {}).get("warn_after", WARN_AFTER)
    if text == "off":
        return None
    try:
        return runner.parse_duration(text)
    except UsageError:
        raise ConfigError(f'{user_path}: [save] warn_after must be a time like 24h or 2d, or "off"') from None


def _folder(user, user_path, table):
    """folder of a table ([save], [history], [archive]) as a Path (~ expanded), or None when it is not set."""
    text = user.get(table, {}).get("folder")
    if text is None:
        return None
    folder = Path(text).expanduser()
    if not folder.is_absolute():
        raise ConfigError(f'{user_path}: [{table}] folder must be a full path or start with ~, e.g. "~/logs/familiar"')
    return folder


def _reconnect(user, user_path):
    text = user.get("monitor", {}).get("reconnect")
    if text is None:
        return ""
    try:
        runner.parse_duration(text)
    except UsageError:
        raise ConfigError(f"{user_path}: [monitor] reconnect must be a time like 10s or 5m; without it a monitor waits "
                          "for its board without a limit") from None
    return text


def _boards_refresh(user, user_path):
    text = user.get("tui", {}).get("boards_refresh", BOARDS_REFRESH)
    try:
        seconds = runner.parse_duration(text)
    except UsageError:
        seconds = 0
    if seconds < 1:
        raise ConfigError(f"{user_path}: [tui] boards_refresh must be a time of at least 1s, like 2s or 1m")
    return seconds


def _outputs(user, user_path):
    where = user.get("tui", {}).get("outputs", OUTPUTS[0])
    if where not in OUTPUTS:
        raise ConfigError(f'{user_path}: [tui] outputs must be "main" (a new output is a tile in Main, the default) or '
                          '"tabs" (in a tab of its own, one for each command)')
    return where


def _views_in_tab(user, user_path):
    listed = user.get("tui", {}).get("views_in_tab", [])
    if not all(name in VIEWS for name in listed):
        raise ConfigError(f"{user_path}: [tui] views_in_tab is a list of the views that open in a tab of their own: "
                          f"{', '.join(VIEWS)}, e.g. [\"builds\"]")
    return tuple(dict.fromkeys(listed))


def parse_path_flags(flags):
    """--path NAME=DIR (given any number of times): {name: dir}."""
    found = {}
    for flag in flags or []:
        name, sep, value = flag.partition("=")
        if not sep or not name or not value:
            raise UsageError(f"--path {flag}: give it as NAME=DIR, e.g. --path scripts=~/dev/scripts")
        found[name] = value
    return found


def open_context(options, environ=None, cwd=None):
    """The Context of one run: the user configuration, then the profile (chosen with it), then the project (named in
    the profile, or the nearest one), then the log of the profile. One of them that is wrong is a ConfigError
    here, before the command starts; as the log is opened last, nothing is in it then."""
    environ = os.environ if environ is None else environ
    cwd = Path.cwd() if cwd is None else Path(cwd)
    user, user_path = _user_config()
    mode = _mode(user, user_path)
    profiles.ensure_default()
    name, chosen_by = profiles.select(options.profile, environ, cwd, user)
    profile_data = profiles.load(name)
    project_path = _project_path(options.config, profile_data, cwd)
    flag_paths = parse_path_flags(options.path_flags)
    project_def = (loading.load(project_path, profile_data.get("paths"), flag_paths, cwd) if project_path
                   else None)
    max_kib, backups = _log_settings(user, user_path)
    warn_after = _warn_after(user, user_path)
    save_folder, history_folder = _folder(user, user_path, "save"), _folder(user, user_path, "history")
    reconnect, boards_refresh = _reconnect(user, user_path), _boards_refresh(user, user_path)
    logger = log.open_log(name, max_kib, backups, options.debug)
    return Context(name, chosen_by, profile_data, user, user_path, project_def, project_path, logger, False,
                   options.debug, warn_after, save_folder, history_folder, flag_paths, cwd, mode=mode,
                   reconnect=reconnect, boards_refresh=boards_refresh,
                   archive_folder=_folder(user, user_path, "archive"), outputs=_outputs(user, user_path),
                   views_in_tab=_views_in_tab(user, user_path), theme=user.get("tui", {}).get("theme") or None)
