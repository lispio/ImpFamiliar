# SPDX-License-Identifier: Apache-2.0
"""The actions (the core) with a FakeUi: what they ask, and what a yes or a no does, without a terminal."""

import os

import pytest

from familiar import actions, boards, log, trust
from familiar.errors import ConfigError, FamiliarError, UsageError

PROJECT = '''[familiar]
format = "v1"

[[commands]]
name = "hello"
help = "say hello"
run = ["echo", "hello"]
'''


@pytest.fixture
def project_file(home):
    path = home / "work" / "familiar.toml"
    path.write_text(PROJECT)
    return path


# --- profiles and configuration ------------------------------------------------------------------------------------

def test_profile_actions_return_the_data_of_json(open_ctx, home):
    ctx = open_ctx()
    created = actions.profile.create(ctx, "lab", project=str(home / "work"))
    work = str((home / "work").resolve())
    assert created["name"] == "lab"
    rows = {r["name"]: r for r in actions.profile.list_all(ctx)}
    assert rows["default"]["active"] and not rows["lab"]["active"]
    assert actions.profile.show(ctx, "lab")["project"] == work


def test_check_without_a_project_says_so(open_ctx):
    data = actions.config.check(open_ctx())
    assert (data["project_config"], data["project_trusted"], data["paths"]) == (None, None, None)


def test_trust_needs_a_project(open_ctx):
    with pytest.raises(ConfigError, match="no project configuration"):
        actions.config.trust(open_ctx())


# --- trust: the yes and the no -------------------------------------------------------------------------------------

def test_trust_shows_the_commands_and_trusts_after_a_yes(open_ctx, project_file):
    ctx = open_ctx(True)
    data, already = actions.config.trust(ctx)
    assert data == {"file": str(project_file.resolve()), "trusted": True} and not already
    question, details = ctx.ui.asked[0]
    assert question == "Trust familiar.toml and let familiar run these commands in profile default?"
    assert details[0].endswith("familiar.toml defines these commands:")
    assert details[1:] == ["  hello:", "    echo hello"]
    assert trust.is_trusted("default", project_file)


def test_a_no_trusts_nothing(open_ctx, project_file):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="familiar.toml is not trusted: nothing was run"):
        actions.config.trust(ctx)
    assert not trust.is_trusted("default", project_file)


def test_yes_given_on_purpose_still_shows_what_is_trusted(open_ctx, project_file):
    ctx = open_ctx()  # no answers: a question would fail
    actions.config.trust(ctx, yes=True)
    assert len(ctx.ui.asked) == 1 and trust.is_trusted("default", project_file)


def test_a_trusted_file_is_not_asked_about_again_until_it_changes(open_ctx, project_file):
    actions.config.trust(open_ctx(True))
    ctx = open_ctx()
    assert actions.config.trust(ctx)[1] and ctx.ui.asked == []
    project_file.write_text(PROJECT + "# changed\n")
    ctx = open_ctx(True)
    assert not actions.config.trust(ctx)[1] and len(ctx.ui.asked) == 1


# --- doctor --------------------------------------------------------------------------------------------------------

def _files(home):
    """Every file but the log (the state folder), with its content."""
    return {p.relative_to(home): p.read_bytes() for p in home.rglob("*") if p.is_file() and "state" not in p.parts}


def test_doctor_returns_findings_and_changes_nothing(open_ctx, home, project_file):
    ctx = open_ctx()  # opening a run makes the profile default: before the doctor
    before = _files(home)
    found = actions.doctor.check(ctx)
    assert found and {f.status for f in found} <= {"ok", "info", "warning", "problem"}
    assert _files(home) == before


def _log(ctx):
    return log.path_of(ctx.profile).read_text()


# --- outputs -------------------------------------------------------------------------------------------------------

BUILDS = '''[familiar]
format = "v1"

[[variants.app]]
name = "small"

[[variants.app]]
name = "big"

[[commands]]
name = "build"
variant = "app"
output = "{builds}/{app.name}"
run = ["true"]

[[commands]]
name = "pc"
output = "{builds}/pc"
run = ["true"]
'''


@pytest.fixture
def builds(home):
    """A project with outputs; build small is built (one file of 1 MiB), build big and pc are not."""
    (home / "work" / "familiar.toml").write_text(BUILDS)
    small = home / "work" / "build" / "small"
    small.mkdir(parents=True)
    (small / "image.bin").write_bytes(b"x" * 2**20)
    return home / "work" / "build"


def test_only_outputs_that_exist_are_listed(open_ctx, builds):
    rows = actions.output.list_all(open_ctx())
    assert [(r["command"], r["variant"], r["path"], r["size"]) for r in rows] == [
        ("build", "small", (builds / "small").resolve(), 2**20)]
    with pytest.raises(UsageError, match="no command 'nope'"):
        actions.output.list_all(open_ctx(), "nope")


@pytest.mark.parametrize("command, variants, all_, error", [
    (None, (), False, "give a COMMAND, or --all"),
    ("build", ("small",), True, "give the variants, or --all, not both"),
    ("pc", ("small",), False, "command 'pc' takes no variant"),
    ("build", (), False, "give the variants of 'build' to remove, or --all"),
    ("build", ("huge",), False, "no variant 'huge' of 'app'"),
])
def test_what_to_remove_must_be_said_clearly(open_ctx, builds, command, variants, all_, error):
    with pytest.raises(UsageError, match=error):
        actions.output.plan_remove(open_ctx(), command, variants, all_)


def test_a_variant_without_an_output_is_told_not_an_error(open_ctx, builds):
    ctx = open_ctx()
    rows = actions.output.plan_remove(ctx, "build", ("small", "big"))
    assert [r["variant"] for r in rows] == ["small"]
    assert ctx.ui.notices == ["build big: no output, nothing to remove"]


def test_removal_shows_the_folders_and_removes_after_a_yes(open_ctx, builds):
    ctx = open_ctx(True, True)  # trust the project, remove
    rows = actions.output.plan_remove(ctx, "build", all_=True)
    actions.output.remove(ctx, rows)
    question, details = ctx.ui.asked[1]
    assert question == "Remove these 1 folder(s) (1.0 MiB)? This cannot be undone."
    assert details == [f"build small  build/small  1.0 MiB  modified {rows[0]['modified']}"]
    assert not (builds / "small").exists()
    assert "outputs removed: build small (1 folder(s), 1.0 MiB)" in _log(ctx)


def test_a_no_removes_nothing(open_ctx, builds):
    ctx = open_ctx(True, False)
    with pytest.raises(FamiliarError, match="nothing was removed"):
        actions.output.remove(ctx, actions.output.plan_remove(ctx, "build", ("small",)))
    assert (builds / "small" / "image.bin").exists()


def test_an_untrusted_project_removes_nothing_and_is_not_asked_further(open_ctx, builds):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="not trusted"):
        actions.output.remove(ctx, actions.output.plan_remove(ctx, "build", ("small",)))
    assert len(ctx.ui.asked) == 1 and (builds / "small").exists()


def test_a_link_as_output_goes_alone(open_ctx, builds, home):
    elsewhere = home / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.txt").write_text("keep")
    (builds / "pc").symlink_to(elsewhere)
    ctx = open_ctx()
    actions.output.remove(ctx, actions.output.plan_remove(ctx, "pc"), yes=True)
    assert not os.path.lexists(builds / "pc") and (elsewhere / "keep.txt").exists()


# --- scripts -------------------------------------------------------------------------------------------------------

SCRIPTS = '''[familiar]
format = "v1"

[paths]
scripts = "{project}/scripts"
'''


@pytest.fixture
def scripts(home):
    (home / "work" / "familiar.toml").write_text(SCRIPTS)
    folder = home / "work" / "scripts"
    folder.mkdir()
    (folder / "hello.sh").write_text("#!/bin/bash\n# Say hello and the arguments.\necho hello \"$@\"\n")
    (folder / "fail.sh").write_text("# Fail on purpose.\nexit 3\n")
    (folder / "tool").write_text("echo not executable, no suffix\n")
    return folder


def test_scripts_are_listed_with_what_they_do(open_ctx, scripts):
    rows, folder = actions.script.list_all(open_ctx())
    assert folder == scripts.resolve()
    assert rows == [{"name": "fail.sh", "help": "Fail on purpose."},
                    {"name": "hello.sh", "help": "Say hello and the arguments."},
                    {"name": "tool", "help": ""}]


def test_a_plan_runs_nothing(open_ctx, scripts, capfd):
    planned = actions.script.plan(open_ctx(), "hello", ["a", "b"])
    assert planned.step == ["bash", str(scripts.resolve() / "hello.sh"), "a", "b"] and planned.arguments == 2
    assert capfd.readouterr().out == ""


@pytest.mark.parametrize("name, error", [
    ("../hello.sh", "give the name of a script"),
    ("nope", "no script 'nope'"),
    ("tool", "tool is not executable: chmod \\+x it, or name it .py or .sh"),
])
def test_a_script_must_be_in_the_folder_and_runnable(open_ctx, scripts, name, error):
    with pytest.raises(UsageError, match=error):
        actions.script.plan(open_ctx(), name)


def test_no_scripts_folder_is_a_configuration_error(open_ctx):
    with pytest.raises(ConfigError, match="no scripts folder"):
        actions.script.plan(open_ctx(), "hello")


def test_a_run_is_saved_logged_and_its_end_told(open_ctx, scripts, capfd):
    ctx = open_ctx()
    result = actions.script.run(ctx, actions.script.plan(ctx, "hello", ["a"]), save="")
    assert result.status == "ok" and capfd.readouterr().out == "hello a\n"
    saved = ctx.ui.notices[0].removeprefix("saving the output to ")
    assert open(saved).read().endswith(" hello a\n")
    assert "script: hello.sh (1 argument)" in _log(ctx) and "script: hello.sh: done" in _log(ctx)


def test_a_failed_script_is_told_with_its_exit_code(open_ctx, scripts):
    ctx = open_ctx()
    result = actions.script.run(ctx, actions.script.plan(ctx, "fail"))
    assert (result.status, result.code) == ("failed", 3)
    assert ctx.ui.notices == ["fail.sh: failed with exit code 3"]
    assert "script: fail.sh: failed with exit code 3" in _log(ctx)


# --- boards --------------------------------------------------------------------------------------------------------

ESP_ID = "AA:BB:CC:00:00:01"
ESP = boards.Port("/dev/ttyACM0", "303a", "1001", ESP_ID, "Espressif")
ESP2 = boards.Port("/dev/ttyACM1", "303a", "1001", "AA:BB:CC:00:00:02", "Espressif")
CH = boards.Port("/dev/ttyUSB0", "1a86", "7523", None, "QinHeng")

BOARD_PROJECT = '''[familiar]
format = "v1"

[[types]]
name = "esp32c6-usb"
vid = "303a"
pid = "1001"
id = "usb-serial"

[[types]]
name = "ch340"
vid = "1a86"
pid = "7523"
id = "ask"
id_hint = "esptool --port {port} read-mac"

[[roles]]
name = "nexus"

[[roles]]
name = "node"
'''


@pytest.fixture
def connected(monkeypatch, home):
    """The ports familiar sees (put in place of the real ones), in a project with board types and roles."""
    (home / "work" / "familiar.toml").write_text(BOARD_PROJECT)
    ports = []
    monkeypatch.setattr(boards, "scan", lambda: list(ports))
    return ports


def test_an_unknown_board_that_presents_itself_is_listed_with_its_id_to_add_it(open_ctx, connected):
    connected.extend([ESP, CH])
    rows = actions.board.list_all(open_ctx())
    assert [(r["port"], r["board"], r["types"], r["id"]) for r in rows] == [
        ("/dev/ttyACM0", None, ["esp32c6-usb"], ESP_ID), ("/dev/ttyUSB0", None, ["ch340"], None)]


def test_add_takes_the_only_unknown_board_that_presents_itself(open_ctx, connected):
    connected.extend([ESP, CH])  # CH does not present itself, so it is not a choice
    ctx = open_ctx()
    assert actions.board.add(ctx, "desk") == {"name": "desk", "type": "esp32c6-usb"}
    assert boards.load()["desk"].id == ESP_ID
    assert "board added: desk (esp32c6-usb)" in _log(ctx) and ESP_ID not in _log(ctx)  # no identifier without --debug


@pytest.mark.parametrize("ports, kwargs, error", [
    ([], {}, "no unknown board connected"),
    ([ESP, ESP2], {}, "several unknown boards connected"),
    ([CH], {"port": "/dev/ttyUSB0"},
     "does not present itself: read its identifier \\(e.g. esptool --port /dev/ttyUSB0 read-mac\\)"),
    ([], {"board_id": "X"}, "with --id and without --port, give --type too"),
    ([], {"board_id": "X", "type_name": "nope"}, "no board type 'nope'"),
    ([], {"port": "/dev/ttyACM9"}, "no USB serial port /dev/ttyACM9 now"),
])
def test_add_says_what_is_missing(open_ctx, connected, ports, kwargs, error):
    connected.extend(ports)
    with pytest.raises(UsageError, match=error):
        actions.board.add(open_ctx(), "desk", **kwargs)
    assert boards.load() == {}


def test_a_board_is_added_once_and_a_name_like_an_id_is_warned_about(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.board.add(ctx, "aabbcc000001", port="/dev/ttyACM0")
    assert ctx.ui.notices[0].startswith("warning: the name 'aabbcc000001' looks like an identifier")
    with pytest.raises(UsageError, match="in the collection already, under another name"):
        actions.board.add(ctx, "desk", port="/dev/ttyACM0")


def test_a_board_that_does_not_present_itself_is_added_with_its_id_and_type(open_ctx, connected):
    ctx = open_ctx()
    assert actions.board.add(ctx, "node-1", type_name="ch340", board_id="11:22:33:44:55:66")["type"] == "ch340"
    rows = actions.board.list_all(ctx, all_=True)
    assert [(r["port"], r["board"]) for r in rows] == [(None, "node-1")]  # in the collection, not connected


def test_roles_follow_the_rules_of_the_project_and_a_rename(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.board.add(ctx, "desk")
    with pytest.raises(UsageError, match="no role 'hub' in familiar.toml \\(roles: nexus, node\\)"):
        actions.board.set_role(ctx, "desk", "hub")
    with pytest.raises(UsageError, match="give a ROLE, or --clear"):
        actions.board.set_role(ctx, "desk")
    assert actions.board.set_role(ctx, "desk", "nexus") == {"name": "desk", "role": "nexus"}
    actions.board.rename(ctx, "desk", "hub-1")
    assert actions.board.list_all(ctx)[0]["board"] == "hub-1" and actions.board.role_of(ctx, "hub-1") == "nexus"
    assert actions.board.set_role(ctx, "hub-1", clear=True)["role"] is None


def test_remove_asks_and_a_no_keeps_the_board_and_its_role(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx(False)
    actions.board.add(ctx, "desk")
    actions.board.set_role(ctx, "desk", "nexus")
    with pytest.raises(FamiliarError, match="board 'desk' was not removed"):
        actions.board.remove(ctx, "desk")
    assert ctx.ui.asked == [("Remove board 'desk' from the collection, with its roles in every profile?", [])]
    assert "desk" in boards.load() and actions.board.role_of(ctx, "desk") == "nexus"


def test_remove_after_a_yes_takes_the_roles_too(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx(True)
    actions.board.add(ctx, "desk")
    actions.board.set_role(ctx, "desk", "nexus")
    assert actions.board.remove(ctx, "desk") == {"name": "desk"}
    assert boards.load() == {} and actions.board.role_of(ctx, "desk") is None


def test_the_board_type_is_the_one_that_fits_or_the_one_named(open_ctx, connected):
    known = actions.board.types(open_ctx())
    assert actions.board.type_for(known, ESP, None).name == "esp32c6-usb"
    assert actions.board.type_for(known, ESP, "ch340").name == "ch340"
    with pytest.raises(UsageError, match="no board type for USB 0403:6001"):
        actions.board.type_for(known, boards.Port("/dev/ttyUSB1", "0403", "6001", "X", None), None)
    assert [r["name"] for r in actions.board.type_rows(open_ctx())] == ["esp32c6-usb", "ch340"]
