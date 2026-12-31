# SPDX-License-Identifier: Apache-2.0
"""familiar command create: a new command at the end of the project configuration."""

import json

import pytest

from familiar import actions
from familiar.project import loading
from familiar.cli.main import main
from familiar.common.errors import EXIT_CONFIG, EXIT_OK, EXIT_USAGE, ConfigError, UsageError
from familiar.config import trust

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
    found = loading.load(lab).commands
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
    command = loading.load(lab).commands["new"]
    assert command.board is board and command.interrupts == (options[1] if options else None)


@pytest.mark.parametrize("argv, message", [
    (("hello", "--", "echo"), "this name is used twice"),
    (("a b", "--", "echo"), "name is required: letters, digits, - and _"),
    (("new", "--group", "a b", "--", "echo"), "group must be a name"),
    (("new", "--", "echo", "{nope}"), "unknown value {nope}"),
    (("new", "--"), "give the command after --"),
    (("new",), "give the command after --"),
    (("new", "--role", "hub", "--", "echo"), "no role 'hub' (roles: node)"),
])
def test_a_wrong_command_is_not_written(capfd, lab, argv, message):
    code, out, err = cli(capfd, "command", "create", *argv)
    assert code == EXIT_USAGE and message in err and out == ""
    assert lab.read_text() == LAB


def test_a_command_gets_the_role_of_the_board_it_is_for(capfd, lab, open_ctx):
    code, out, err = cli(capfd, "command", "create", "put", "--role", "node", "--", "flash", "{port}")
    assert code == EXIT_OK and 'role = "node"' in lab.read_text()
    assert loading.load(lab).commands["put"].role == "node"
    rows = {row["name"]: row for row in actions.act_run.commands(open_ctx())}
    assert rows["put"]["role"] == "node" and rows["hello"]["role"] is None


@pytest.mark.parametrize("line, message", [
    ('role = "hub"', "command 'new': no role 'hub' (roles: node)"),
    ("role = 5", "command 'new': role must be a string"),
    ('role = "a b"', "command 'new': role must be the name of a role"),
])
def test_the_role_of_a_command_in_the_file_is_checked(lab, line, message):
    lab.write_text(LAB + f'\n\n[[commands]]\nname = "new"\n{line}\nrun = ["true"]\n')
    with pytest.raises(ConfigError) as e:
        loading.load(lab)
    assert message in str(e.value)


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


def test_a_port_written_in_the_command_is_a_warning_only(capfd, lab):
    code, out, err = cli(capfd, "command", "create", "new", "--", "flash", "--port=/dev/ttyACM3")
    assert code == EXIT_OK and "warning: /dev/ttyACM3 may be another board" in err
    assert "new" in loading.load(lab).commands


def test_a_command_on_a_board_that_will_not_ask_is_told(open_ctx, lab):
    ctx = open_ctx()
    warnings = actions.act_command.create(ctx, "quiet", ["flash", "{port}"])["warnings"]
    assert len(warnings) == 1 and "no question before" in warnings[0]
    created = actions.act_command.create(ctx, "asks", ["flash", "{port}"], interrupts="The board restarts.")
    assert created["warnings"] == []


@pytest.mark.parametrize("arguments, told", [
    (["--dev-id", "{port}"], True), (["--dev-id={port}"], True), (["--dev-id", "{probe}"], False),
    (["--esp-device", "{port}"], False),
])
def test_the_port_in_place_of_the_programmer_is_a_warning(open_ctx, lab, arguments, told):
    warnings = actions.act_command.create(open_ctx(), "put", ["west", "flash", *arguments], interrupts="It restarts.",
                                          dry_run=True)["warnings"]
    assert [w.startswith("--dev-id takes") for w in warnings] == [True] * told


@pytest.mark.parametrize("text, run", [
    ("west build -b 'a b' -- \"-DX=y z\"\n", ["west", "build", "-b", "a b", "--", "-DX=y z"]),
    ("west flash \\\n  --esp-device {port}", ["west", "flash", "--esp-device", "{port}"]),
    ("grep 'a|b $HOME' \"it's & <that>\" \\$5", ["grep", "a|b $HOME", "it's & <that>", "$5"]),
])
def test_a_command_is_read_as_the_terminal_does(text, run):
    assert actions.act_command.read(text) == run


def test_the_home_folder_is_put_in_as_the_shell_does(monkeypatch):
    monkeypatch.setenv("HOME", "/home/me")
    assert actions.act_command.read("ls ~/src '--at=~/src'") == ["ls", "/home/me/src", "--at=~/src"]


@pytest.mark.parametrize("text, message", [
    ("west build && west flash", "& in the command needs a shell"),
    ("ls | wc -l", "| in the command needs a shell"),
    ("echo $HOME", "$ in the command needs a shell"),
    ('echo "$(date)"', "$ in the command needs a shell"),
    ("echo one\necho two", "a second line in the command needs a shell"),
    ("BOARD=x west build", "put env before it"),
    ("echo 'one", "a quote in the command is not closed"),
    ("  \n", "the command is empty"),
])
def test_what_only_a_shell_does_is_refused(text, message):
    with pytest.raises(UsageError) as e:
        actions.act_command.read(text)
    assert message in str(e.value)


def test_familiar_asks_about_the_file_changed_by_a_new_command(open_ctx, lab):
    ctx = open_ctx(True)
    actions.act_config.trust(ctx)
    assert trust.is_trusted(ctx.profile, lab)
    actions.act_command.create(ctx, "new", ["echo"])
    assert not trust.is_trusted(ctx.profile, lab)


def test_the_log_has_the_name_and_not_the_command(open_ctx, lab, home):
    ctx = open_ctx()
    actions.act_command.create(ctx, "new", ["echo", "SECRET"], about="PRIVATE")
    text = "".join(f.read_text() for f in (home / "state").rglob("*.log"))
    assert "command created: new" in text and "SECRET" not in text and "PRIVATE" not in text


# --- edit and remove -------------------------------------------------------------------------------------------------

def test_a_command_is_changed_after_a_yes_and_the_rest_stays(capfd, lab):
    code, out, err = cli(capfd, "command", "edit", "hello", "--about", "says hello", "--yes")
    assert code == EXIT_OK and "command 'hello' changed" in out and '+help = "says hello"' in err
    assert lab.read_text() == LAB.replace('run = ["echo", "hello"]', 'help = "says hello"\nrun = ["echo", "hello"]')


def test_a_change_needs_an_answer_and_a_dry_run_writes_nothing(capfd, lab):
    code, out, err = cli(capfd, "command", "edit", "hello", "--", "echo", "hi")
    assert code == EXIT_USAGE and "needs your answer" in err and lab.read_text() == LAB
    code, out, err = cli(capfd, "command", "edit", "hello", "--dry-run", "--", "echo", "hi")
    assert code == EXIT_OK and '-run = ["echo", "hello"]' in out and '+run = ["echo", "hi"]' in out
    assert lab.read_text() == LAB


@pytest.mark.parametrize("argv, message", [
    (("nope", "--about", "x"), "no command 'nope'"),
    (("hello",), "give what changes"),
    (("hello", "--about", ""), "'hello' is like that already"),
    (("hello", "--role", "hub"), "no role 'hub' (roles: node)"),
    (("hello", "--group", "a b"), "group must be a name"),
])
def test_a_wrong_change_is_not_written(capfd, lab, argv, message):
    code, out, err = cli(capfd, "command", "edit", *argv, "--yes")
    assert code == EXIT_USAGE and message in err and lab.read_text() == LAB


def test_a_comment_in_a_line_that_changes_is_a_warning(capfd, lab):
    lab.write_text(LAB.replace('run = ["echo", "hello"]', 'run = ["echo", "hello"]  # keep'))
    code, out, err = cli(capfd, "command", "edit", "hello", "--dry-run", "--", "echo", "hi")
    assert code == EXIT_OK
    assert 'warning: its comments in the lines that change go: run = ["echo", "hello"]  # keep' in err


def test_what_a_command_with_several_steps_runs_is_changed_in_the_file(capfd, lab):
    lab.write_text(LAB + '\n\n[[commands]]\nname = "two"\nsteps = [["true"], ["false"]]\n')
    code, out, err = cli(capfd, "command", "edit", "two", "--yes", "--", "echo")
    assert code == EXIT_USAGE and "has several steps: change them in familiar.toml yourself" in err
    assert cli(capfd, "command", "edit", "two", "--about", "two steps", "--yes")[0] == EXIT_OK
    assert loading.load(lab).commands["two"].steps == (("true",), ("false",))


def test_a_command_on_a_board_gets_board_with_interrupts(capfd, lab):
    assert cli(capfd, "command", "edit", "hello", "--interrupts", "The board restarts.", "--yes")[0] == EXIT_OK
    command = loading.load(lab).commands["hello"]
    assert command.board and command.interrupts == "The board restarts."


def test_a_command_is_removed_after_a_yes(capfd, lab):
    code, out, err = cli(capfd, "command", "remove", "hello")
    assert code == EXIT_USAGE and "needs your answer" in err and lab.read_text() == LAB
    code, out, err = cli(capfd, "command", "remove", "hello", "--yes")
    assert code == EXIT_OK and "command 'hello' removed" in out
    assert lab.read_text() == LAB.replace('\n[[commands]]\nname = "hello"   # a comment\nrun = ["echo", "hello"]\n', "")
    assert loading.load(lab).commands == {}


def test_the_log_has_the_name_of_a_change_and_not_what_it_is(open_ctx, lab, home):
    actions.act_command.edit(open_ctx(), "hello", ["echo", "SECRET"], yes=True)
    actions.act_command.remove(open_ctx(), "hello", yes=True)
    text = "".join(f.read_text() for f in (home / "state").rglob("*.log"))
    assert "command changed: hello" in text and "command removed: hello" in text and "SECRET" not in text
