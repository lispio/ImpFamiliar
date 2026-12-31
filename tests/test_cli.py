# SPDX-License-Identifier: Apache-2.0
import json
import sys
import types

import pytest

from familiar import __version__, actions
from familiar.history import board_history
from familiar.tui import start
from familiar.boards import inventory, ports, usb
from familiar.cli.main import main
from familiar.common import log, paths
from familiar.common.errors import EXIT_CONFIG, EXIT_OK, EXIT_USAGE


def run(capsys, *argv):
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"familiar {__version__}"


def test_no_command_shows_help_and_is_a_usage_error(capsys):
    code, out, err = run(capsys)
    assert code == EXIT_USAGE and "COMMAND" in err
    code, out, err = run(capsys, "profile")
    assert code == EXIT_USAGE and "create" in err


def test_first_run_makes_the_default_profile(capsys):
    code, out, err = run(capsys, "--json", "profile", "list")
    assert code == EXIT_OK
    rows = json.loads(out)
    assert [(r["name"], r["active"]) for r in rows] == [("default", True)]


def test_create_and_use_a_profile(capsys, home):
    (home / "work" / "fw").mkdir()
    assert run(capsys, "profile", "create", "lab", "--project", str(home / "work"))[0] == EXIT_OK
    code, out, err = run(capsys, "--json", "config", "check")
    data = json.loads(out)
    assert (data["profile"], data["chosen_by"]) == ("lab", "project folder")
    assert data["project_config"] is None
    assert json.loads(run(capsys, "--profile", "default", "--json", "config", "check")[1])["profile"] == "default"


def test_project_config_is_found_and_checked(capsys, home):
    (home / "work" / "familiar.toml").write_text('[familiar]\nformat = "v1"\n')
    data = json.loads(run(capsys, "--json", "config", "check")[1])
    assert data["project_config"] == str(home / "work" / "familiar.toml")
    (home / "work" / "familiar.toml").write_text('[familiar]\nformat = "v1"\n[builds]\nx = 1\n')
    code, out, err = run(capsys, "config", "check")
    assert code == EXIT_CONFIG and "familiar.toml:3: unknown table [builds]" in err


def test_config_option_takes_any_file_name(capsys, home):
    (home / "my-lab.toml").write_text('[familiar]\nformat = "v1"\n')
    data = json.loads(run(capsys, "--config", str(home / "my-lab.toml"), "--json", "config", "check")[1])
    assert data["project_config"] == str(home / "my-lab.toml")
    code, out, err = run(capsys, "--config", str(home / "none.toml"), "config", "check")
    assert code == EXIT_CONFIG and "no such file (--config)" in err


def test_unknown_profile_is_a_usage_error(capsys):
    code, out, err = run(capsys, "--profile", "nope", "config", "check")
    assert code == EXIT_USAGE and "no profile 'nope'" in err


def test_log_has_no_paths_unless_debug(capsys, home):
    (home / "work" / "familiar.toml").write_text('[familiar]\nformat = "v1"\n')
    run(capsys, "config", "check")
    text = log.path_of("default").read_text()
    assert "start: familiar" in text and "project configuration: familiar.toml" in text
    assert str(home) not in text
    code, out, err = run(capsys, "--debug", "config", "check")
    assert "debug mode" in err
    assert str(home) in log.path_of("default").read_text()


def test_failure_is_logged_without_its_message(capsys, home):
    (home / "work" / "familiar.toml").write_text('[familiar]\nformat = "v1"\n')
    run(capsys, "profile", "show", "nope")
    text = log.path_of("default").read_text()
    assert "profile show failed (UsageError), exit code 2" in text
    assert "nope" not in text


# --- the mode: what a bare familiar opens --------------------------------------------------------------------------

def user_config(text):
    path = paths.config_dir() / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[familiar]\nformat = "v1"\n' + text)
    return path


@pytest.fixture
def opened(monkeypatch):
    """Textual is there (a module in its place) and the TUI is recorded instead of opened: the profiles it got."""
    monkeypatch.setitem(sys.modules, "textual", types.ModuleType("textual"))
    calls = []
    monkeypatch.setattr(start, "main", lambda ctx: calls.append(ctx.profile) or EXIT_OK)
    return calls


def test_with_mode_tui_a_bare_familiar_opens_the_tui(capsys, opened):
    user_config('mode = "tui"\n')
    assert run(capsys)[0] == EXIT_OK and opened == ["default"]


def test_familiar_tui_opens_it_whatever_the_mode(capsys, opened):
    assert run(capsys, "tui")[0] == EXIT_OK and opened == ["default"]


def test_familiar_cli_and_every_command_given_stay_in_the_command_line(capsys, opened):
    user_config('mode = "tui"\n')
    code, out, err = run(capsys, "cli")
    assert code == EXIT_USAGE and "COMMAND" in err
    assert run(capsys, "profile", "list")[0] == EXIT_OK
    assert run(capsys, "board")[0] == EXIT_USAGE  # a group: its help, not the TUI
    assert opened == []


def test_the_default_mode_is_cli(capsys, opened):
    code, out, err = run(capsys)
    assert code == EXIT_USAGE and "COMMAND" in err and opened == []


def test_without_textual_the_tui_says_how_to_get_it(capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "textual", None)  # import textual fails
    code, out, err = run(capsys, "tui")
    assert code == EXIT_USAGE and 'pip install "imp-familiar[tui]"' in err and "mode" not in err
    path = user_config('mode = "tui"\n')
    code, out, err = run(capsys)
    assert code == EXIT_USAGE and f'or set mode = "cli" in {path}' in err


def test_an_unknown_mode_is_a_configuration_error(capsys):
    user_config('mode = "gui"\n')
    for argv in ((), ("profile", "list")):
        code, out, err = run(capsys, *argv)
        assert code == EXIT_CONFIG and '[familiar] mode must be "cli" or "tui"' in err


def test_config_check_shows_the_mode(capsys):
    user_config('mode = "tui"\n')
    assert "mode:           tui (a bare familiar opens it)" in run(capsys, "config", "check")[1]
    assert json.loads(run(capsys, "--json", "config", "check")[1])["mode"] == "tui"


def test_config_path_sets_the_folder_of_the_saves_and_clear_gives_the_default_again(capsys, home):
    path = user_config("# mine\n")
    logs = (home / "logs").resolve()
    logs.mkdir()
    code, out, err = run(capsys, "config", "path", "save", str(logs))
    assert code == EXIT_OK and out.strip() == f"save folder: {logs} (from user config), for every profile"
    assert "# mine" in path.read_text()
    text = log.path_of("default").read_text()
    assert "config path set: save" in text and str(logs) not in text  # the folder only with --debug
    assert f"save folder:    {logs} (from user config)" in run(capsys, "config", "check")[1]
    folders = json.loads(run(capsys, "--json", "config", "check")[1])["user_paths"]
    assert folders == {"save": {"path": str(logs), "from": "user config"},
                       "history": {"path": str(paths.data_dir()), "from": "default"},
                       "archive": {"path": str(paths.data_dir() / "archive"), "from": "default"}}
    code, out, err = run(capsys, "config", "path", "save", "--clear")
    assert code == EXIT_OK and out.strip() == f"save folder: {paths.data_dir()} (from default), for every profile"


def test_another_history_folder_says_where_the_history_until_now_stays(capsys, home):
    logs = (home / "logs").resolve()
    logs.mkdir()
    assert "stays" not in run(capsys, "config", "path", "history", str(logs))[1]  # no history yet
    board_history.add("added", "desk", logs)
    code, out, err = run(capsys, "config", "path", "history", "--clear")
    assert code == EXIT_OK and f"stays where it was and is not shown any more: {logs / board_history.FILE}" in out
    assert (logs / board_history.FILE).is_file()


@pytest.mark.parametrize("argv, message", [
    (("save", "nope"), "no such folder"),
    (("save",), "give a FOLDER, or --clear"),
    (("save", ".", "--clear"), "give a FOLDER, or --clear"),
])
def test_config_path_is_checked(capsys, argv, message):
    code, out, err = run(capsys, "config", "path", *argv)
    assert code == EXIT_USAGE and message in err and not (paths.config_dir() / "config.toml").exists()


def test_board_list_says_what_uses_a_port(capsys, monkeypatch):
    monkeypatch.setattr(usb, "scan", lambda: [usb.Port("/dev/ttyACM0", "303a", "1001", None, "Espressif")])
    monkeypatch.setattr(ports, "holders", lambda device: [ports.Holder(123, "picocom", False)])
    code, out, err = run(capsys, "board", "list")
    assert code == EXIT_OK and out.strip().endswith(", in use by picocom")
    assert json.loads(run(capsys, "--json", "board", "list")[1])[0]["in_use"] == ["picocom"]


def test_boards_refresh_is_2s_or_what_the_user_configuration_says(open_ctx):
    assert open_ctx().boards_refresh == 2
    user_config('[tui]\nboards_refresh = "1m"\n')
    assert open_ctx().boards_refresh == 60


@pytest.mark.parametrize("value", ['"0s"', '"fast"', '"2"'])
def test_boards_refresh_must_be_a_time_of_at_least_1s(capsys, value):
    user_config(f"[tui]\nboards_refresh = {value}\n")
    code, out, err = run(capsys, "profile", "list")
    assert code == EXIT_CONFIG and "[tui] boards_refresh must be a time of at least 1s, like 2s or 1m" in err


def test_outputs_are_in_main_or_in_tabs_and_set_outputs_writes_only_that(open_ctx, capsys):
    assert open_ctx().outputs == "main"
    path = user_config('[tui]\nboards_refresh = "1m"  # mine\n')
    actions.act_config.set_outputs(open_ctx(), "tabs")
    assert open_ctx().outputs == "tabs" and 'boards_refresh = "1m"  # mine' in path.read_text()
    actions.act_config.set_outputs(open_ctx(), "main")  # the default: the key goes
    assert open_ctx().outputs == "main" and "outputs" not in path.read_text()
    user_config('[tui]\noutputs = "tiles"\n')
    code, out, err = run(capsys, "profile", "list")
    assert code == EXIT_CONFIG and '[tui] outputs must be "main"' in err


def test_the_colour_theme_is_kept_in_one_line_and_the_default_takes_it_away(open_ctx, capsys):
    assert open_ctx().theme is None
    path = user_config('[tui]\nboards_refresh = "1m"  # mine\n')
    actions.act_config.set_theme(open_ctx(), "nord", "textual-dark")
    assert open_ctx().theme == "nord" and 'boards_refresh = "1m"  # mine' in path.read_text()
    actions.act_config.set_theme(open_ctx(), "textual-dark", "textual-dark")  # the default: the key goes
    assert open_ctx().theme is None and "theme" not in path.read_text()
    user_config("[tui]\ntheme = 3\n")
    code, out, err = run(capsys, "profile", "list")
    assert code == EXIT_CONFIG and "theme" in err


def test_the_views_in_a_tab_are_kept_in_one_line_of_the_user_configuration(open_ctx, capsys):
    assert open_ctx().views_in_tab == ()
    path = user_config('[tui]\nboards_refresh = "1m"  # mine\n')
    listed = actions.act_config.set_view_in_tab(open_ctx(), "builds", True, ())
    listed = actions.act_config.set_view_in_tab(open_ctx(), "history", True, listed)  # the line changes
    assert open_ctx().views_in_tab == ("builds", "history") and 'boards_refresh = "1m"  # mine' in path.read_text()
    listed = actions.act_config.set_view_in_tab(open_ctx(), "builds", False, listed)
    assert open_ctx().views_in_tab == ("history",)
    actions.act_config.set_view_in_tab(open_ctx(), "history", False, listed)  # none: the key goes
    assert "views_in_tab" not in path.read_text()
    user_config('[tui]\nviews_in_tab = ["builds", "keys"]\n')
    code, out, err = run(capsys, "profile", "list")
    assert code == EXIT_CONFIG and "[tui] views_in_tab is a list of the views that open in a tab" in err


def test_reconnect_is_a_time_or_not_set(open_ctx, capsys):
    assert open_ctx().reconnect == ""
    user_config('[monitor]\nreconnect = "10s"\n')
    assert open_ctx().reconnect == "10s"
    user_config('[monitor]\nreconnect = "5"\n')
    code, out, err = run(capsys, "profile", "list")
    assert code == EXIT_CONFIG and "[monitor] reconnect must be a time like 10s or 5m" in err


def test_board_note_and_board_list_with_it(capsys, monkeypatch):
    monkeypatch.setattr(usb, "scan", lambda: [usb.Port("/dev/ttyACM0", "303a", "1001", "AA:01", "Espressif")])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp", "AA:01")})
    code, out, err = run(capsys, "board", "note", "desk", "loose USB socket")
    assert code == EXIT_OK and out.strip() == "board 'desk' has a new note"
    assert run(capsys, "board", "list")[1].strip() == "/dev/ttyACM0: desk (esp); note: loose USB socket"
    assert json.loads(run(capsys, "--json", "board", "list")[1])[0]["note"] == "loose USB socket"
    assert run(capsys, "board", "note", "desk", "--clear")[1].strip() == "board 'desk' has no note"
    code, out, err = run(capsys, "board", "note", "desk")
    assert code == EXIT_USAGE and "give a NOTE, or --clear" in err


def test_profile_path_sets_a_folder_shows_it_and_clear_takes_it_away(capsys, home):
    tools = (home / "tools").resolve()
    tools.mkdir()
    code, out, err = run(capsys, "profile", "path", "scripts", str(tools))
    assert code == 0 and out.strip() == f"profile default: scripts = {tools}"
    code, out, err = run(capsys, "profile", "show")
    assert out.splitlines()[-2:] == ["paths:", f"  scripts  {tools}"]
    text = log.path_of("default").read_text()
    assert "profile path set: scripts" in text and str(tools) not in text  # the folder only with --debug
    code, out, err = run(capsys, "profile", "path", "scripts", "--clear")
    assert code == 0 and out.strip() == "profile default has no path scripts"


@pytest.mark.parametrize("argv, message", [
    (("workdir", "."), "invalid path name 'workdir'"),
    (("Scripts", "."), "invalid path name 'Scripts'"),
    (("scripts", "nope"), "no such folder"),
    (("scripts",), "give a FOLDER, or --clear"),
    (("scripts", ".", "--clear"), "give a FOLDER, or --clear"),
])
def test_profile_path_is_checked(capsys, home, argv, message):
    code, out, err = run(capsys, "profile", "path", *argv)
    assert code == EXIT_USAGE and message in err
