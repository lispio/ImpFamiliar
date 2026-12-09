# SPDX-License-Identifier: Apache-2.0
import json
import sys
import types

import pytest

from familiar import __version__, log, paths, tui
from familiar.cli import main
from familiar.errors import EXIT_CONFIG, EXIT_OK, EXIT_USAGE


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
    monkeypatch.setattr(tui, "main", lambda ctx: calls.append(ctx.profile) or EXIT_OK)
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
