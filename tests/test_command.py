# SPDX-License-Identifier: Apache-2.0
"""familiar command create: a new command at the end of the project configuration."""

import json

import pytest

from familiar import actions, project, trust
from familiar.cli import main
from familiar.errors import EXIT_CONFIG, EXIT_OK, EXIT_USAGE

LAB = """[familiar]
format = "v1"

[[commands]]
name = "hello"   # a comment
run = ["echo", "hello"]

[[roles]]
name = "node"
# the end, without a new line"""


@pytest.fixture
def lab(home):
    path = home / "work" / "familiar.toml"
    path.write_text(LAB)
    return path


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def test_a_new_command_is_added_and_runs(capfd, lab):
    code, out, err = cli(capfd, "command", "create", "say", "--group", "try", "--about", 'a "quoted" [help]',
                         "--", "echo", "a b", "ż\\", "--", "-x")
    assert code == EXIT_OK and "command 'say' added" in out and err == ""
    assert lab.read_text().startswith(LAB + "\n")
    found = project.load(lab).commands
    assert list(found) == ["hello", "say"]
    assert found["say"].group == "try" and found["say"].help == 'a "quoted" [help]' and not found["say"].board
    assert found["say"].steps == (("echo", "a b", "ż\\", "--", "-x"),)
    code, out, err = cli(capfd, "run", "say", "--yes")
    assert code == EXIT_OK and "a b ż\\ -- -x" in out


@pytest.mark.parametrize("options, run, board", [
    ((), ("flash", "--port", "{port}"), True),
    ((), ("flash", "--dev-id={probe}"), True),
    (("--interrupts", "The board restarts."), ("flash",), True),
    ((), ("build", "{builds}/app"), False),
])
def test_a_command_works_on_a_board_when_it_uses_one(capfd, lab, options, run, board):
    assert cli(capfd, "command", "create", "new", *options, "--", *run)[0] == EXIT_OK
    command = project.load(lab).commands["new"]
    assert command.board is board and command.interrupts == (options[1] if options else None)


@pytest.mark.parametrize("argv, message", [
    (("hello", "--", "echo"), "this name is used twice"),
    (("a b", "--", "echo"), "name is required: letters, digits, - and _"),
    (("new", "--group", "a b", "--", "echo"), "group must be a name"),
    (("new", "--", "echo", "{nope}"), "unknown value {nope}"),
    (("new", "--"), "give the command after --"),
    (("new",), "give the command after --"),
])
def test_a_wrong_command_is_not_written(capfd, lab, argv, message):
    code, out, err = cli(capfd, "command", "create", *argv)
    assert code == EXIT_USAGE and message in err and out == ""
    assert lab.read_text() == LAB


def test_a_dry_run_shows_what_would_be_written(capfd, lab):
    code, out, err = cli(capfd, "command", "create", "new", "--dry-run", "--", "echo", "a b")
    assert code == EXIT_OK and 'run = ["echo", "a b"]' in out
    data = json.loads(cli(capfd, "--json", "command", "create", "new", "--dry-run", "--", "echo")[1])
    assert "[[commands]]" in data["text"] and not data["written"]
    assert lab.read_text() == LAB


def test_commands_written_in_another_way_are_left_alone(capfd, lab):
    text = 'commands = [{ name = "one", run = ["true"] }]\n[familiar]\nformat = "v1"\n'
    lab.write_text(text)
    code, out, err = cli(capfd, "command", "create", "new", "--", "echo")
    assert code == EXIT_CONFIG and "add this yourself" in err and lab.read_text() == text


def test_a_port_written_in_the_command_is_a_warning_only(open_ctx, lab):
    ctx = open_ctx()
    actions.command.create(ctx, "new", ["flash", "--port=/dev/ttyACM3"])
    assert len(ctx.ui.notices) == 1 and "/dev/ttyACM3 may be another board" in ctx.ui.notices[0]
    assert "new" in project.load(lab).commands


def test_a_command_on_a_board_that_will_not_ask_is_told(open_ctx, lab):
    ctx = open_ctx()
    actions.command.create(ctx, "quiet", ["flash", "{port}"])
    assert len(ctx.ui.notices) == 1 and "no question before" in ctx.ui.notices[0]
    actions.command.create(ctx, "asks", ["flash", "{port}"], interrupts="The board restarts.")
    assert len(ctx.ui.notices) == 1


def test_familiar_asks_about_the_file_changed_by_a_new_command(open_ctx, lab):
    ctx = open_ctx(True)
    actions.config.trust(ctx)
    assert trust.is_trusted(ctx.profile, lab)
    actions.command.create(ctx, "new", ["echo"])
    assert not trust.is_trusted(ctx.profile, lab)


def test_the_log_has_the_name_and_not_the_command(open_ctx, lab, home):
    ctx = open_ctx()
    actions.command.create(ctx, "new", ["echo", "SECRET"], about="PRIVATE")
    text = "".join(f.read_text() for f in (home / "state").rglob("*.log"))
    assert "command created: new" in text and "SECRET" not in text and "PRIVATE" not in text
