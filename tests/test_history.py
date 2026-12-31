# SPDX-License-Identifier: Apache-2.0
"""The history of the boards: what is written down, and whose it is after a rename or a removal."""

import json
import stat

import pytest

from familiar import actions
from familiar.history import board_history
from familiar.boards import inventory, monitor as serial_monitor, ports, usb
from familiar.cli.main import main
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE
from familiar.config import profiles

from data import ESP, ESP_ID

LAB = """\
[familiar]
format = "v1"

[project]
name = "Lab"

[[types]]
name = "esp"
vid = "303a"
pid = "1001"
id = "usb-serial"
read_id = ["true"]

[[variants.app]]
name = "small"

[[commands]]
name = "flash"
variant = "app"
board = true
run = ["true"]

[[commands]]
name = "bad"
board = true
args = true
run = ["sh", "-c", "exit 7"]

[[commands]]
name = "gone"
board = true
run = ["no-such-program-x"]

[[commands]]
name = "build"
run = ["true"]

[[commands]]
name = "make"
variant = "app"
run = ["sh", "-c", "echo image > image.bin"]
archive_flash = ["image.bin"]

[[commands]]
name = "flash-file"
variant = "app"
board = true
needs = "image.bin"
run = ["test", "-f", "{file}"]

[[commands]]
name = "make-on"
variant = "app"
board = true
run = ["sh", "-c", "echo image > image.bin"]
archive_flash = ["image.bin"]
"""


@pytest.fixture
def lab(home, monkeypatch):
    """The project, desk connected and in the collection; nothing in the history yet."""
    (home / "work" / "familiar.toml").write_text(LAB)
    monkeypatch.setattr(usb, "scan", lambda: [ESP])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp", ESP_ID, "a secret note")})
    return home


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def events():
    found, wrong = board_history.read()
    assert wrong == 0
    return found


def test_a_run_on_a_board_is_written_down_with_its_result(capfd, lab):
    assert cli(capfd, "run", "flash", "small", "--yes")[0] == EXIT_OK
    assert cli(capfd, "run", "bad", "--yes", "--", "my argument")[0] == EXIT_FAILED
    cli(capfd, "run", "build", "--yes")  # not on a board: not here
    flash, bad = events()
    assert tuple(flash) == board_history.FIELDS  # every field, always
    assert (flash["event"], flash["board"], flash["command"], flash["variant"]) == ("run", "desk", "flash", "small")
    assert (flash["result"], flash["exit_code"], flash["project"], flash["profile"]) == ("ok", 0, "Lab", "default")
    assert (bad["result"], bad["exit_code"], bad["variant"], bad["pipeline"]) == ("failed", 7, None, None)
    assert flash["id"] != bad["id"] and flash["time"].endswith("+00:00")


def test_a_build_of_the_archive_flashed_is_written_down_with_its_id(open_ctx, lab, home):
    copy = home / "kept" / "image.bin"
    copy.parent.mkdir()
    copy.write_text("old\n")
    kept = actions.act_archive.Kept("small-2026-12-28T14-02-11", copy.parent, {"variant": "small"}, copy, ())
    ctx = open_ctx()
    assert actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash-file", build=kept), yes=True).status == "ok"
    [event] = events()
    assert (event["command"], event["variant"], event["build"]) == ("flash-file", "small", kept.id)
    assert actions.act_history.what(event) == f"flash-file small, build {kept.id}"


def test_archive_flash_on_a_board_writes_down_the_build(capfd, lab):
    assert cli(capfd, "run", "make", "small", "--yes")[0] == EXIT_OK  # not on a board: kept, not here
    [row] = json.loads(cli(capfd, "--json", "archive", "list")[1])
    assert cli(capfd, "run", "flash-file", "small", "--yes")[0] == EXIT_OK  # the file of needs: no build
    assert cli(capfd, "archive", "flash", "latest", "flash-file", "--yes")[0] == EXIT_OK
    plain, kept = events()
    assert (plain["command"], plain["build"]) == ("flash-file", None)
    assert (kept["command"], kept["variant"], kept["board"]) == ("flash-file", "small", "desk")
    assert kept["build"] == row["id"]
    code, out, err = cli(capfd, "board", "history", "desk")
    assert code == EXIT_OK and f"flash-file small, build {row['id']}" in out.splitlines()[0]  # the newest first


def test_a_build_kept_by_a_run_on_a_board_is_written_down_and_is_a_build_of_the_board(open_ctx, capfd, lab):
    assert cli(capfd, "run", "make", "small", "--yes")[0] == EXIT_OK  # not on a board: not of desk
    assert cli(capfd, "run", "make-on", "small", "--yes")[0] == EXIT_OK
    assert cli(capfd, "archive", "flash", "latest", "flash-file", "--yes")[0] == EXIT_OK
    rows = json.loads(cli(capfd, "--json", "archive", "list")[1])
    on_board, made = (r["id"] for r in rows)  # the newest first
    keeps, flashes = events()
    assert (keeps["command"], keeps["kept"], keeps["build"]) == ("make-on", on_board, None)
    assert (flashes["command"], flashes["kept"], flashes["build"]) == ("flash-file", None, on_board)
    assert actions.act_history.what(keeps) == f"make-on small, kept {on_board}"
    assert actions.act_history.builds_of(open_ctx(), "desk") == {on_board} and made != on_board
    assert actions.act_history.builds_of(open_ctx(), "nobody") == set()


def test_a_build_kept_for_a_board_is_written_down_as_built_and_is_a_build_of_the_board(open_ctx, capfd, lab):
    assert cli(capfd, "run", "make", "small", "--for", "desk", "--yes")[0] == EXIT_OK
    [row] = json.loads(cli(capfd, "--json", "archive", "list")[1])
    [built] = events()
    assert (built["event"], built["board"], built["command"], built["variant"]) == ("built", "desk", "make", "small")
    assert (built["kept"], built["build"], built["result"], built["exit_code"]) == (row["id"], None, "ok", 0)
    assert actions.act_history.what(built) == f"make small for the board, kept {row['id']}"
    assert actions.act_history.builds_of(open_ctx(), "desk") == {row["id"]}
    data = json.loads(cli(capfd, "--json", "run", "make", "small", "--for", "desk", "--dry-run")[1])
    assert (data["for"], data["warnings"]) == ("desk", [])
    assert len(events()) == 1  # a dry run writes nothing down


@pytest.mark.parametrize("argv, message", [
    (("make", "small", "--for", "nobody"), "no board 'nobody' in the collection"),
    (("build", "--for", "desk"), "--for is for a command that keeps its build"),
    (("make-on", "small", "--for", "desk"), "command 'make-on' works on a board"),
])
def test_for_is_only_for_a_board_of_the_collection_and_a_build_kept_without_a_board(capfd, lab, argv, message):
    code, out, err = cli(capfd, "run", *argv, "--yes")
    assert code == EXIT_USAGE and message in err and events() == []


def test_a_build_for_a_board_without_its_role_is_a_warning(capfd, lab, home):
    (home / "work" / "familiar.toml").write_text(LAB.replace('name = "small"\n', 'name = "small"\nrole = "nexus"\n', 1))
    code, out, err = cli(capfd, "--json", "run", "make", "small", "--for", "desk", "--dry-run")
    assert code == EXIT_OK, err
    data = json.loads(out)
    assert data["warnings"] == ["The build small is for nexus, the board desk has no role."]
    profiles.ensure_default()
    profiles.set_role("default", "desk", "hub")
    data = json.loads(cli(capfd, "--json", "run", "make", "small", "--for", "desk", "--dry-run")[1])
    assert data["warnings"] == ["The build small is for nexus, the board desk is hub."]
    profiles.set_extra_roles("default", "desk", ["nexus"])  # an extra role only beside a role of the board
    assert json.loads(cli(capfd, "--json", "run", "make", "small", "--for", "desk", "--dry-run")[1])["warnings"] == []


def test_a_line_written_before_the_build_field_is_read_with_it_null(capfd, lab):
    line = {key: None for key in board_history.FIELDS if key != "build"} | {
        "schema": 1, "id": "x", "time": "2026-12-01T10:00:00+00:00", "event": "run", "board": "desk",
        "profile": "default", "command": "flash", "variant": "small", "result": "ok"}
    board_history.path().parent.mkdir(parents=True, exist_ok=True)
    board_history.path().write_text(json.dumps(line) + "\n")
    [event] = events()
    assert event["build"] is None and actions.act_history.what(event) == "flash small"


def test_a_program_that_is_not_there_is_a_failed_run(capfd, lab):
    assert cli(capfd, "run", "gone", "--yes")[0] != EXIT_OK
    assert [(e["command"], e["result"]) for e in events()] == [("gone", "failed")]


def test_nothing_private_is_in_the_file_and_only_the_user_reads_it(capfd, lab, home):
    cli(capfd, "run", "bad", "--yes", "--", "my argument")
    cli(capfd, "board", "note", "desk", "another note")
    text = board_history.path().read_text()
    assert not any(part in text for part in (ESP_ID, "note", "my argument", str(home), "/dev/"))
    assert stat.S_IMODE(board_history.path().stat().st_mode) == 0o600


def test_the_monitor_and_identify_are_written_down(open_ctx, lab, monkeypatch):
    class Opened:
        def close(self):
            pass

    monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: Opened())
    monkeypatch.setattr(serial_monitor, "run", lambda *args: "disconnected")
    actions.act_monitor.watch(open_ctx())
    actions.act_board.identify(open_ctx(True), "/dev/ttyACM0")
    assert [(e["event"], e["result"]) for e in events()] == [("monitor", "disconnected"), ("identify", "ok")]


def test_the_history_follows_a_new_name_and_starts_again_after_a_removal(capfd, lab):
    cli(capfd, "run", "flash", "small", "--yes")
    cli(capfd, "board", "rename", "desk", "hub")
    cli(capfd, "board", "role", "hub", "nexus")
    out = cli(capfd, "board", "history", "hub")[1].splitlines()
    assert [line.split("  ")[1].strip() for line in out] == ["role nexus", "renamed from desk", "flash small"]
    assert cli(capfd, "board", "history", "desk")[0] == EXIT_USAGE  # called otherwise now
    cli(capfd, "board", "remove", "hub", "--yes")
    assert cli(capfd, "board", "history", "hub")[1].count("\n") == 4  # removed: its history is still there
    cli(capfd, "board", "add", "hub")
    out = cli(capfd, "board", "history", "hub")[1]
    assert "added" in out and out.count("\n") == 1  # a board of the same name, but a new one


def test_the_history_is_one_for_every_profile(capfd, lab):
    profiles.create("other")
    cli(capfd, "--profile", "other", "run", "flash", "small", "--yes")
    assert "flash small  ok  Lab, profile other" in cli(capfd, "board", "history", "desk")[1]


def test_the_list_of_boards_shows_the_last_run(capfd, lab):
    assert cli(capfd, "board", "list")[1].strip() == "/dev/ttyACM0: desk (esp); note: a secret note"
    cli(capfd, "run", "flash", "small", "--yes")
    cli(capfd, "run", "bad", "--yes")
    assert "; last run: bad (failed), 2" in cli(capfd, "board", "list")[1]
    row = json.loads(cli(capfd, "--json", "board", "list")[1])[0]
    assert row["last_run"]["command"] == "bad" and row["last_used"] == row["last_run"]["time"]


def test_last_says_how_many_and_every_board_is_shown_without_a_name(capfd, lab):
    for _ in range(3):
        cli(capfd, "run", "flash", "small", "--yes")
    out = cli(capfd, "board", "history", "--last", "2")[1].splitlines()
    assert len(out) == 2 and all("desk" in line for line in out)
    assert cli(capfd, "board", "history", "--last", "0")[0] == EXIT_USAGE
    code, out, err = cli(capfd, "board", "history", "nope")
    assert code == EXIT_USAGE and "no board 'nope' in the collection, nor in the history" in err


def test_this_project_shows_only_what_was_done_in_it(capfd, lab, home):
    other = home / "other.toml"
    other.write_text(LAB.replace('"Lab"', '"Other"'))
    cli(capfd, "run", "flash", "small", "--yes")
    cli(capfd, "--config", str(other), "run", "bad", "--yes")
    assert cli(capfd, "board", "history", "desk")[1].count("\n") == 2
    out = cli(capfd, "board", "history", "desk", "--this-project")[1]
    assert out.count("\n") == 1 and "flash small" in out
    (home / "work" / "familiar.toml").unlink()
    code, out, err = cli(capfd, "board", "history", "desk", "--this-project")
    assert code == EXIT_CONFIG and "no project configuration" in err


def test_the_folder_of_the_history_is_in_the_user_configuration(capfd, lab, home):
    user = home / "config" / "familiar" / "config.toml"
    user.write_text(f'[familiar]\nformat = "v1"\n\n[history]\nfolder = "{home / "mine"}"\n')
    cli(capfd, "run", "flash", "small", "--yes")
    assert (home / "mine" / board_history.FILE).is_file() and not board_history.path().exists()
    assert "flash small" in cli(capfd, "board", "history", "desk")[1]
    assert "last run: flash small" in cli(capfd, "board", "list")[1]
    user.write_text('[familiar]\nformat = "v1"\n\n[history]\nfolder = "mine"\n')
    code, out, err = cli(capfd, "board", "history")
    assert code == EXIT_CONFIG and "[history] folder must be a full path or start with ~" in err


def test_a_board_without_a_history(capfd, lab):
    assert cli(capfd, "board", "history", "desk")[1].strip() == "no history of board 'desk' yet"
    assert cli(capfd, "board", "history")[1].strip() == "no history yet"


def test_lines_that_are_not_events_are_skipped_and_told_about(capfd, lab):
    cli(capfd, "run", "flash", "small", "--yes")
    with board_history.path().open("a") as f:
        f.write('half a li\n{"schema": 2, "event": "run", "board": "desk", "time": "2030-01-01T00:00:00+00:00"}\n[]\n')
    code, out, err = cli(capfd, "board", "history", "desk")
    assert code == EXIT_OK and out.count("\n") == 1 and "warning: 3 line(s) of" in err


def test_a_history_that_cannot_be_written_does_not_stop_the_work(capfd, lab, monkeypatch):
    def full(event, board, **values):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(board_history, "add", full)
    code, out, err = cli(capfd, "run", "flash", "small", "--yes")
    assert code == EXIT_OK and "warning: the history of the boards cannot be written" in err
