# SPDX-License-Identifier: Apache-2.0
"""The actions (the core) with a FakeUi: what they ask, and what a yes or a no does, without a terminal."""

import os
import threading
from dataclasses import replace

import pytest
import serial

from familiar import actions
from familiar.boards import inventory, monitor as serial_monitor, ports, usb
from familiar.common import log
from familiar.common.errors import ConfigError, FamiliarError, UsageError
from familiar.config import profiles, trust

from data import CH, ESP, ESP2, ESP_ID, RUN_PROJECT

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
    created = actions.act_profile.create(ctx, "lab", project=str(home / "work"))
    work = str((home / "work").resolve())
    assert created["name"] == "lab"
    rows = {r["name"]: r for r in actions.act_profile.list_all(ctx)}
    assert rows["default"]["active"] and not rows["lab"]["active"]
    assert actions.act_profile.show(ctx, "lab")["project"] == work


def test_check_without_a_project_says_so(open_ctx):
    data = actions.act_config.check(open_ctx())
    assert (data["project_config"], data["project_trusted"], data["paths"]) == (None, None, None)


def test_trust_needs_a_project(open_ctx):
    with pytest.raises(ConfigError, match="no project configuration"):
        actions.act_config.trust(open_ctx())


# --- trust: the yes and the no -------------------------------------------------------------------------------------

def test_trust_shows_the_commands_and_trusts_after_a_yes(open_ctx, project_file):
    ctx = open_ctx(True)
    data, already = actions.act_config.trust(ctx)
    assert data == {"file": str(project_file.resolve()), "pipelines_file": None, "trusted": True} and not already
    question, details = ctx.ui.asked[0]
    assert question == "Trust familiar.toml and let familiar run these commands in profile default?"
    assert details[0].endswith("familiar.toml defines these commands:")
    assert details[1:] == ["  hello:", "    echo hello"]
    assert trust.is_trusted("default", project_file)


def test_a_no_trusts_nothing(open_ctx, project_file):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="familiar.toml is not trusted: nothing was run"):
        actions.act_config.trust(ctx)
    assert not trust.is_trusted("default", project_file)


def test_yes_given_on_purpose_still_shows_what_is_trusted(open_ctx, project_file):
    ctx = open_ctx()  # no answers: a question would fail
    actions.act_config.trust(ctx, yes=True)
    assert len(ctx.ui.asked) == 1 and trust.is_trusted("default", project_file)


def test_a_trusted_file_is_not_asked_about_again_until_it_changes(open_ctx, project_file):
    actions.act_config.trust(open_ctx(True))
    ctx = open_ctx()
    assert actions.act_config.trust(ctx)[1] and ctx.ui.asked == []
    project_file.write_text(PROJECT + "# changed\n")
    ctx = open_ctx(True)
    assert not actions.act_config.trust(ctx)[1] and len(ctx.ui.asked) == 1


# --- doctor --------------------------------------------------------------------------------------------------------

def _files(home):
    """Every file but the log (the state folder), with its content."""
    return {p.relative_to(home): p.read_bytes() for p in home.rglob("*") if p.is_file() and "state" not in p.parts}


def test_doctor_returns_findings_and_changes_nothing(open_ctx, home, project_file):
    ctx = open_ctx()  # opening a run makes the profile default: before the doctor
    before = _files(home)
    found = actions.act_doctor.check(ctx)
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
    rows = actions.act_output.list_all(open_ctx())
    assert [(r["command"], r["variant"], r["path"], r["size"]) for r in rows] == [
        ("build", "small", (builds / "small").resolve(), 2**20)]
    with pytest.raises(UsageError, match="no command 'nope'"):
        actions.act_output.list_all(open_ctx(), "nope")


@pytest.mark.parametrize("command, variants, all_, error", [
    (None, (), False, "give a COMMAND, or --all"),
    ("build", ("small",), True, "give the variants, or --all, not both"),
    ("pc", ("small",), False, "command 'pc' takes no variant"),
    ("build", (), False, "give the variants of 'build' to remove, or --all"),
    ("build", ("huge",), False, "no variant 'huge' of 'app'"),
])
def test_what_to_remove_must_be_said_clearly(open_ctx, builds, command, variants, all_, error):
    with pytest.raises(UsageError, match=error):
        actions.act_output.plan_remove(open_ctx(), command, variants, all_)


def test_a_variant_without_an_output_is_told_not_an_error(open_ctx, builds):
    ctx = open_ctx()
    rows = actions.act_output.plan_remove(ctx, "build", ("small", "big"))
    assert [r["variant"] for r in rows] == ["small"]
    assert ctx.ui.notices == ["build big: no output, nothing to remove"]


def test_removal_shows_the_folders_and_removes_after_a_yes(open_ctx, builds):
    ctx = open_ctx(True, True)  # trust the project, remove
    rows = actions.act_output.plan_remove(ctx, "build", all_=True)
    actions.act_output.remove(ctx, rows)
    question, details = ctx.ui.asked[1]
    assert question == "Remove these 1 folder(s) (1.0 MiB)? This cannot be undone."
    assert details == [f"build small  build/small  1.0 MiB  modified {rows[0]['modified']}"]
    assert not (builds / "small").exists()
    assert "outputs removed: build small (1 folder(s), 1.0 MiB)" in _log(ctx)


def test_a_no_removes_nothing(open_ctx, builds):
    ctx = open_ctx(True, False)
    with pytest.raises(FamiliarError, match="nothing was removed"):
        actions.act_output.remove(ctx, actions.act_output.plan_remove(ctx, "build", ("small",)))
    assert (builds / "small" / "image.bin").exists()


def test_an_untrusted_project_removes_nothing_and_is_not_asked_further(open_ctx, builds):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="not trusted"):
        actions.act_output.remove(ctx, actions.act_output.plan_remove(ctx, "build", ("small",)))
    assert len(ctx.ui.asked) == 1 and (builds / "small").exists()


def test_a_link_as_output_goes_alone(open_ctx, builds, home):
    elsewhere = home / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.txt").write_text("keep")
    (builds / "pc").symlink_to(elsewhere)
    ctx = open_ctx()
    actions.act_output.remove(ctx, actions.act_output.plan_remove(ctx, "pc"), yes=True)
    assert not os.path.lexists(builds / "pc") and (elsewhere / "keep.txt").exists()


# --- scripts -------------------------------------------------------------------------------------------------------

SCRIPTS = '''[familiar]
format = "v1"

[paths]
scripts = "{project}/scripts"
'''


@pytest.fixture
def scripts(home):
    """The folder of the scripts: one that works, one that fails, and a file that cannot be run."""
    (home / "work" / "familiar.toml").write_text(SCRIPTS)
    folder = home / "work" / "scripts"
    folder.mkdir()
    (folder / "hello.sh").write_text("#!/bin/bash\n# Say hello and the arguments.\necho hello \"$@\"\n")
    (folder / "fail.sh").write_text("# Fail on purpose.\nexit 3\n")
    (folder / "tool").write_text("echo not executable, no suffix\n")
    return folder


def test_scripts_are_listed_with_what_they_do(open_ctx, scripts):
    rows, where = actions.act_script.list_all(open_ctx())
    folder = scripts.resolve()
    assert where == str(folder)
    assert rows == [{"name": name, "help": text, "folder": folder.name, "path": str(folder / name)} for name, text in (
        ("fail.sh", "Fail on purpose."), ("hello.sh", "Say hello and the arguments."), ("tool", ""))]


def test_a_plan_runs_nothing(open_ctx, scripts):
    ctx = open_ctx()
    planned = actions.act_script.plan(ctx, "hello", ["a", "b"])
    assert planned.step == ["bash", str(scripts.resolve() / "hello.sh"), "a", "b"] and planned.arguments == 2
    assert ctx.ui.output.getvalue() == b""


@pytest.mark.parametrize("name, error", [
    ("../hello.sh", "give the name of a script"),
    ("nope", "no script 'nope'"),
    ("tool", "tool is not executable: chmod \\+x it, or name it .py or .sh"),
])
def test_a_script_must_be_in_the_folder_and_runnable(open_ctx, scripts, name, error):
    with pytest.raises(UsageError, match=error):
        actions.act_script.plan(open_ctx(), name)


def test_no_scripts_folder_is_a_configuration_error(open_ctx):
    with pytest.raises(ConfigError, match="no scripts folder"):
        actions.act_script.plan(open_ctx(), "hello")


def test_a_run_is_saved_logged_and_its_end_told(open_ctx, scripts, capfd):
    ctx = open_ctx()
    result = actions.act_script.run(ctx, actions.act_script.plan(ctx, "hello", ["a"]), save="")
    assert result.status == "ok" and ctx.ui.output.getvalue() == b"hello a\n"
    assert capfd.readouterr().out == ""  # nothing goes to the terminal past the view
    saved = ctx.ui.notices[0].removeprefix("saving the output to ")
    assert open(saved).read().endswith(" hello a\n")
    assert "script: hello.sh (1 argument)" in _log(ctx) and "script: hello.sh: done" in _log(ctx)


def test_a_failed_script_is_told_with_its_exit_code(open_ctx, scripts):
    ctx = open_ctx()
    result = actions.act_script.run(ctx, actions.act_script.plan(ctx, "fail"))
    assert (result.status, result.code) == ("failed", 3)
    assert ctx.ui.notices == ["fail.sh: failed with exit code 3"]
    assert "script: fail.sh: failed with exit code 3" in _log(ctx)


# --- boards --------------------------------------------------------------------------------------------------------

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
    monkeypatch.setattr(usb, "scan", lambda: list(ports))
    return ports


def test_an_unknown_board_that_presents_itself_is_listed_with_its_id_to_add_it(open_ctx, connected):
    connected.extend([ESP, CH])
    rows = actions.act_board.list_all(open_ctx())
    assert [(r["port"], r["board"], r["types"], r["id"]) for r in rows] == [
        ("/dev/ttyACM0", None, ["esp32c6-usb"], ESP_ID), ("/dev/ttyUSB0", None, ["ch340"], None)]


def test_a_port_in_use_says_by_what(open_ctx, connected, monkeypatch):
    connected.extend([ESP, CH])
    held = {"/dev/ttyACM0": [ports.Holder(123, "picocom", False), ports.Holder(77, "familiar", True)]}
    monkeypatch.setattr(ports, "holders", lambda device: held.get(device, []))
    rows = actions.act_board.list_all(open_ctx())
    assert [r["in_use"] for r in rows] == [["picocom", "familiar monitor"], []]


def test_a_note_is_written_shown_kept_by_a_rename_and_never_logged(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.act_board.add(ctx, "desk")
    note = actions.act_board.set_note(ctx, "desk", "  secret 1234 socket  ")
    assert note == {"name": "desk", "note": "secret 1234 socket"}
    assert actions.act_board.list_all(ctx)[0]["note"] == "secret 1234 socket"
    actions.act_board.rename(ctx, "desk", "bench")
    assert inventory.load()["bench"].note == "secret 1234 socket"
    assert actions.act_board.set_note(ctx, "bench", clear=True) == {"name": "bench", "note": None}
    assert inventory.load()["bench"].note == ""
    assert "board note changed: desk" in _log(ctx) and "board note cleared: bench" in _log(ctx)
    assert "secret 1234" not in _log(ctx)


@pytest.mark.parametrize("kwargs, error", [
    ({}, "give a NOTE, or --clear"),
    ({"note": "x", "clear": True}, "give a NOTE, or --clear"),
    ({"note": "   "}, "the note is empty; to take it away: --clear"),
    ({"note": "x" * 201}, "a note has at most 200 characters"),
    ({"note": "a\nb"}, "a note is one line of text"),
])
def test_a_note_must_be_one_short_line(open_ctx, connected, kwargs, error):
    connected.append(ESP)
    ctx = open_ctx()
    actions.act_board.add(ctx, "desk")
    with pytest.raises(UsageError, match=error):
        actions.act_board.set_note(ctx, "desk", **kwargs)
    with pytest.raises(UsageError, match="no board 'nope' in the collection"):
        actions.act_board.set_note(ctx, "nope", "x")


def test_the_details_of_a_board_hide_its_id_without_debug(open_ctx, connected):
    connected.extend([ESP, CH])
    ctx = open_ctx()
    actions.act_board.add(ctx, "desk")
    data = actions.act_board.details(ctx, "desk")
    assert (data["board"], data["type"], data["usb"], data["id_kind"], data["id"]) == (
        "desk", "esp32c6-usb", "303a:1001", "usb-serial", None)
    assert actions.act_board.details(ctx, "/dev/ttyUSB0")["type"] == "ch340"  # unknown: the only type that fits
    assert data["has_id"] and ESP_ID not in _log(ctx) and data["role_help"] is None  # no role yet
    shown = actions.act_board.details(ctx, "desk", show_id=True)
    assert shown["id"] == ESP_ID and "board id shown on screen: desk" in _log(ctx) and ESP_ID not in _log(ctx)
    assert not actions.act_board.details(ctx, "/dev/ttyUSB0", show_id=True)["has_id"]  # it does not present itself
    ctx.debug = True
    assert actions.act_board.details(ctx, "desk")["id"] == ESP_ID
    with pytest.raises(UsageError, match="no board 'nope'"):
        actions.act_board.details(ctx, "nope")


def test_add_takes_the_only_unknown_board_that_presents_itself(open_ctx, connected):
    connected.extend([ESP, CH])  # CH does not present itself, so it is not a choice
    ctx = open_ctx()
    assert actions.act_board.add(ctx, "desk") == {"name": "desk", "type": "esp32c6-usb", "tools": []}
    assert inventory.load()["desk"].id == ESP_ID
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
        actions.act_board.add(open_ctx(), "desk", **kwargs)
    assert inventory.load() == {}


def test_a_board_is_added_once_and_a_name_like_an_id_is_warned_about(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.act_board.add(ctx, "aabbcc000001", port="/dev/ttyACM0")
    assert ctx.ui.notices[0].startswith("warning: the name 'aabbcc000001' looks like an identifier")
    with pytest.raises(UsageError, match="in the collection already, under another name"):
        actions.act_board.add(ctx, "desk", port="/dev/ttyACM0")


def test_a_board_that_does_not_present_itself_is_added_with_its_id_and_type(open_ctx, connected):
    ctx = open_ctx()
    assert actions.act_board.add(ctx, "node-1", type_name="ch340", board_id="11:22:33:44:55:66")["type"] == "ch340"
    rows = actions.act_board.list_all(ctx, all_=True)
    assert [(r["port"], r["board"]) for r in rows] == [(None, "node-1")]  # in the collection, not connected


def test_roles_follow_the_rules_of_the_project_and_a_rename(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.act_board.add(ctx, "desk")
    with pytest.raises(UsageError, match="no role 'hub' \\(roles: nexus, node\\); add it: familiar role add hub"):
        actions.act_board.set_role(ctx, "desk", "hub")
    with pytest.raises(UsageError, match="give a ROLE, or --clear"):
        actions.act_board.set_role(ctx, "desk")
    assert actions.act_board.set_role(ctx, "desk", "nexus") == {"name": "desk", "role": "nexus", "extra_roles": []}
    actions.act_board.rename(ctx, "desk", "hub-1")
    assert actions.act_board.list_all(ctx)[0]["board"] == "hub-1" and actions.act_board.role_of(ctx, "hub-1") == "nexus"
    assert actions.act_board.set_role(ctx, "hub-1", clear=True)["role"] is None


def test_extra_roles_need_a_main_role_and_never_take_its_place(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.act_board.add(ctx, "desk")
    with pytest.raises(UsageError, match="has no role: give it a role first"):
        actions.act_board.add_extra(ctx, "desk", "nexus")
    actions.act_board.set_role(ctx, "desk", "node")
    data = actions.act_board.add_extra(ctx, "desk", "nexus")
    assert data == {"name": "desk", "role": "node", "extra_roles": ["nexus"]}
    with pytest.raises(UsageError, match="nexus is an extra role of board 'desk' already"):
        actions.act_board.add_extra(ctx, "desk", "nexus")
    with pytest.raises(UsageError, match="node is the role of board 'desk' already"):
        actions.act_board.add_extra(ctx, "desk", "node")
    with pytest.raises(UsageError, match="no role 'hub'"):
        actions.act_board.add_extra(ctx, "desk", "hub")  # not defined
    with pytest.raises(UsageError, match="nexus is an extra role of board 'desk': remove it first"):
        actions.act_board.set_role(ctx, "desk", "nexus")
    with pytest.raises(UsageError, match="has extra roles \\(nexus\\): remove them first"):
        actions.act_board.set_role(ctx, "desk", clear=True)
    assert actions.act_board.list_all(ctx)[0]["extra_roles"] == ["nexus"]
    actions.act_board.rename(ctx, "desk", "hub-1")
    assert actions.act_board.extra_roles_of(ctx, "hub-1") == ["nexus"]
    with pytest.raises(UsageError, match="node is not an extra role of board 'hub-1' \\(extra roles: nexus\\)"):
        actions.act_board.remove_extra(ctx, "hub-1", "node")
    assert actions.act_board.remove_extra(ctx, "hub-1", "nexus")["extra_roles"] == []
    assert actions.act_board.set_role(ctx, "hub-1", clear=True)["role"] is None
    assert "extra role added: desk + nexus" in _log(ctx) and "extra role removed: hub-1 - nexus" in _log(ctx)


def test_roles_lists_the_roles_of_the_project_then_the_others_with_their_boards(open_ctx, connected):
    ctx = open_ctx()
    profiles.set_role("default", "desk", "nexus")
    profiles.set_role("default", "xiao", "node")
    profiles.set_extra_roles("default", "xiao", ["nexus"])
    profiles.set_role("default", "old", "probe")  # a role familiar.toml does not have
    assert actions.act_role.roles(ctx) == [
        {"name": "nexus", "help": None, "source": "project", "allowed": True, "boards": ["desk"],
         "extra_boards": ["xiao"]},
        {"name": "node", "help": None, "source": "project", "allowed": True, "boards": ["xiao"], "extra_boards": []},
        {"name": "probe", "help": None, "source": None, "allowed": False, "boards": ["old"], "extra_boards": []}]


def test_roles_are_added_in_the_profile_beside_those_of_the_project(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx()
    actions.act_board.add(ctx, "desk")
    assert actions.act_role.add_role(ctx, "probe", " a test probe ") == {"name": "probe", "help": "a test probe",
                                                                      "source": "profile"}
    assert list(actions.act_role.allowed_roles(ctx)) == ["nexus", "node", "probe"]
    assert actions.act_board.set_role(ctx, "desk", "probe")["role"] == "probe"
    with pytest.raises(UsageError, match="nexus is a role of familiar.toml: it is defined there"):
        actions.act_role.add_role(ctx, "nexus")
    with pytest.raises(UsageError, match="role 'probe' is defined already"):
        actions.act_role.add_role(ctx, "probe")
    with pytest.raises(UsageError, match="one line of text"):
        actions.act_role.add_role(ctx, "x", "two\nlines")
    assert actions.act_role.set_role_help(ctx, "probe")["help"] is None
    with pytest.raises(UsageError, match="nexus is a role of familiar.toml: change what it means there"):
        actions.act_role.set_role_help(ctx, "nexus", "x")
    with pytest.raises(UsageError, match="role 'probe' is used by: desk; take it away from them first"):
        actions.act_role.remove_role(ctx, "probe")
    actions.act_board.set_role(ctx, "desk", clear=True)
    assert actions.act_role.remove_role(ctx, "probe") == {"name": "probe"}
    with pytest.raises(UsageError, match="no role 'probe' defined in profile default"):
        actions.act_role.remove_role(ctx, "probe")
    assert "role added: probe" in _log(ctx) and "a test probe" not in _log(ctx)  # what it means: never logged


def test_without_a_project_a_role_defined_in_the_profile_limits_the_names(open_ctx, home, monkeypatch):
    monkeypatch.setattr(usb, "scan", lambda: [ESP])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID)})
    ctx = open_ctx()
    assert actions.act_board.set_role(ctx, "desk", "anything")["role"] == "anything"  # none defined: any name
    actions.act_role.add_role(ctx, "hub")
    with pytest.raises(UsageError, match="no role 'other' \\(roles: hub\\); add it: familiar role add other"):
        actions.act_board.set_role(ctx, "desk", "other")
    rows = actions.act_role.roles(ctx)
    assert [(r["name"], r["source"], r["allowed"]) for r in rows] == [("hub", "profile", True),
                                                                    ("anything", None, False)]


def test_remove_asks_and_a_no_keeps_the_board_and_its_role(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx(False)
    actions.act_board.add(ctx, "desk")
    actions.act_board.set_role(ctx, "desk", "nexus")
    with pytest.raises(FamiliarError, match="board 'desk' was not removed"):
        actions.act_board.remove(ctx, "desk")
    assert ctx.ui.asked == [("Remove board 'desk' from the collection, with its roles in every profile?", [])]
    assert "desk" in inventory.load() and actions.act_board.role_of(ctx, "desk") == "nexus"


def test_remove_after_a_yes_takes_the_roles_too(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx(True)
    actions.act_board.add(ctx, "desk")
    actions.act_board.set_role(ctx, "desk", "nexus")
    assert actions.act_board.remove(ctx, "desk") == {"name": "desk"}
    assert inventory.load() == {} and actions.act_board.role_of(ctx, "desk") is None


def test_a_damaged_profile_stops_a_rename_and_a_remove_before_anything_changes(open_ctx, connected):
    connected.append(ESP)
    ctx = open_ctx(True)
    actions.act_board.add(ctx, "desk")
    actions.act_board.set_role(ctx, "desk", "nexus")
    profiles.create("other")  # after default, so it is read after it
    profiles.path_of("other").write_text("x = [")
    with pytest.raises(ConfigError, match="invalid TOML"):
        actions.act_board.rename(ctx, "desk", "hub")
    with pytest.raises(ConfigError, match="invalid TOML"):
        actions.act_board.remove(ctx, "desk")
    assert list(inventory.load()) == ["desk"] and actions.act_board.role_of(ctx, "desk") == "nexus"


def test_the_board_type_is_the_one_that_fits_or_the_one_named(open_ctx, connected):
    known = actions.act_board.types(open_ctx())
    assert actions.act_board.type_for(known, ESP, None).name == "esp32c6-usb"
    assert actions.act_board.type_for(known, ESP, "ch340").name == "ch340"
    with pytest.raises(UsageError, match="no board type for USB 0403:6001"):
        actions.act_board.type_for(known, usb.Port("/dev/ttyUSB1", "0403", "6001", "X", None), None)
    assert [r["name"] for r in actions.act_board.type_rows(open_ctx())] == ["esp32c6-usb", "ch340"]


# --- run -----------------------------------------------------------------------------------------------------------

@pytest.fixture
def lab(monkeypatch, home):
    """The project RUN_PROJECT (data.py), with the board desk (role nexus) connected on a free port; nothing is built
    yet."""
    (home / "work" / "familiar.toml").write_text(RUN_PROJECT)
    monkeypatch.setattr(usb, "scan", lambda: [ESP])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID)})
    profiles.ensure_default()  # as the first run of familiar does: the role goes into this profile
    profiles.set_role("default", "desk", "nexus")
    return home / "work"


def _built(work, *names):
    for name in names:
        (work / "build" / name).mkdir(parents=True)
        (work / "build" / name / "image.bin").write_bytes(b"image")


def test_the_commands_and_the_kinds_of_their_variants(open_ctx, lab):
    ctx = open_ctx()
    assert [r["name"] for r in actions.act_run.commands(ctx)] == ["build", "flash", "hello", "two", "say"]
    _built(lab, "small")
    assert actions.act_run.variants(ctx, "hello")[1:] == ("none", [])
    kind, rows = actions.act_run.variants(ctx, "build")[1:]
    assert kind == "built" and [(r["name"], r["size"]) for r in rows] == [("small", 5), ("big", None)]
    assert [r["name"] for r in actions.act_run.variants(ctx, "build", built_only=True)[2]] == ["small"]
    assert [r["name"] for r in actions.act_run.variants(ctx, "flash")[2]] == ["small"]  # ready: small only
    with pytest.raises(UsageError, match="command 'hello' has no output"):
        actions.act_run.variants(ctx, "hello", built_only=True)


def test_the_only_ready_variant_is_taken_and_told(open_ctx, lab):
    _built(lab, "small")
    ctx = open_ctx()
    planned = actions.act_run.plan(ctx, "flash")
    assert planned.variant.name == "small" and planned.label == "flash small"
    assert ctx.ui.notices == ["flash: small (the only one ready)"]
    assert planned.steps == [["sh", "-c", 'echo "flashed $0" > flashed.txt', "/dev/ttyACM0"]]


def test_with_several_ready_the_user_chooses(open_ctx, lab):
    _built(lab, "small", "big")
    ctx = open_ctx(1)
    assert actions.act_run.plan(ctx, "flash", role="nexus").variant.name == "big"
    question, options = ctx.ui.asked[0]
    assert question == "Which one for 'flash'?" and [o.split()[0] for o in options] == ["small", "big"]


@pytest.mark.parametrize("kwargs, error", [
    ({"name": "flash"}, "nothing ready for 'flash': it needs"),
    ({"name": "build"}, "command 'build' needs a variant of 'app'"),
    ({"name": "hello", "board_name": "desk"}, "command 'hello' does not work on a board \\(--board\\)"),
    ({"name": "hello", "extra": ["x"]}, "command 'hello' takes no arguments after --"),
    ({"name": "nope"}, "no command 'nope'"),
])
def test_a_plan_says_what_is_wrong(open_ctx, lab, kwargs, error):
    with pytest.raises(UsageError, match=error):
        actions.act_run.plan(open_ctx(), **kwargs)


def test_a_dry_run_runs_nothing(open_ctx, lab):
    _built(lab, "small")
    ctx = open_ctx()
    data = actions.act_run.dry_run(ctx, actions.act_run.plan(ctx, "flash", "small"))
    assert data["board"] == "desk (role nexus)" and data["workdir"] == str(lab.resolve())
    assert not (lab / "flashed.txt").exists() and "dry run: flash small" in _log(ctx)


def test_a_missing_file_says_how_to_make_it(open_ctx, lab):
    ctx = open_ctx()
    planned = actions.act_run.plan(ctx, "flash", "small")
    with pytest.raises(UsageError, match="build/small/image.bin does not exist; "
                                         "make it with: familiar run build small"):
        actions.act_run.run(ctx, planned)


def test_an_untrusted_project_runs_nothing(open_ctx, lab):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="not trusted: nothing was run"):
        actions.act_run.run(ctx, actions.act_run.plan(ctx, "hello"))
    assert not (lab / "hello.txt").exists()


def test_a_trusted_run_runs_and_is_logged(open_ctx, lab):
    ctx = open_ctx(True)
    result = actions.act_run.run(ctx, actions.act_run.plan(ctx, "hello"))
    assert result.status == "ok" and (lab / "hello.txt").read_text() == "hello\n"
    assert "run: hello (1 step)" in _log(ctx) and "run: hello: done" in _log(ctx)


def test_the_step_that_failed_is_told(open_ctx, lab):
    ctx = open_ctx(True)
    result = actions.act_run.run(ctx, actions.act_run.plan(ctx, "two"))
    assert (result.status, result.step) == ("failed", 2)
    assert ctx.ui.notices == ["two: step 2 of 2 failed with exit code 1"]


def test_arguments_after_dashes_go_to_the_last_step(open_ctx, lab):
    assert actions.act_run.plan(open_ctx(), "say", extra=["a", "b"]).steps == [["echo", "a", "b"]]


def test_a_board_action_is_said_and_a_no_does_nothing(open_ctx, lab):
    _built(lab, "small")
    ctx = open_ctx(True, False)  # trust the project, then no to the board
    with pytest.raises(FamiliarError, match="nothing was done"):
        actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small"))
    question, details = ctx.ui.asked[1]
    assert question == "flash small on desk (role nexus)?"
    assert details == ["familiar: desk (role nexus): The board restarts."]
    assert not (lab / "flashed.txt").exists()
    assert "not done: flash small on desk (role nexus) (the user said no)" in _log(ctx)


def test_a_board_action_after_a_yes_runs_and_is_logged_as_a_user_action(open_ctx, lab):
    _built(lab, "small")
    ctx = open_ctx(True, True)
    assert actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small")).status == "ok"
    assert (lab / "flashed.txt").read_text() == "flashed /dev/ttyACM0\n"
    assert "user action: flash small on desk (role nexus)" in _log(ctx) and ESP_ID not in _log(ctx)


def test_a_build_for_another_role_is_warned_about(open_ctx, lab):
    _built(lab, "big")
    ctx = open_ctx(True, True)
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "big"))
    assert ctx.ui.asked[1][1][1] == "familiar: desk (role nexus): The build big is for node, this board is nexus."


def test_a_build_for_a_role_on_a_board_without_a_role_is_warned_about(open_ctx, lab):
    _built(lab, "small")
    profiles.set_role("default", "desk", None)  # the only board connected, chosen without --board or --role
    ctx = open_ctx(True, True)
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small"))
    assert ctx.ui.asked[1][1][1] == "familiar: desk: The build small is for nexus, this board has no role."


def test_a_build_for_an_extra_role_of_the_board_is_not_warned_about(open_ctx, lab):
    _built(lab, "big")
    profiles.set_extra_roles("default", "desk", ["node"])  # desk: role nexus, extra role node
    ctx = open_ctx(True, True)
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "big", role="node", also_extra=True))
    question, details = ctx.ui.asked[1]
    assert question == "flash big on desk (extra role node)?"
    assert not any("is for" in d for d in details)


def test_a_command_without_variants_for_another_role_is_warned_about(open_ctx, lab):
    with (lab / "familiar.toml").open("a") as f:
        f.write('\n[[commands]]\nname = "put"\nboard = true\nrole = "node"\ninterrupts = "The board restarts."\n'
                'run = ["true", "{port}"]\n')
    ctx = open_ctx(True, True)
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "put"))
    assert ctx.ui.asked[1][1][1] == "familiar: desk (role nexus): The command put is for node, this board is nexus."


def test_the_role_of_the_variant_goes_before_the_role_of_the_command(open_ctx, lab):
    path = lab / "familiar.toml"
    path.write_text(path.read_text().replace('board = true\ninterrupts', 'board = true\nrole = "node"\ninterrupts'))
    _built(lab, "small")
    ctx = open_ctx(True, True)
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small"))
    assert not any("is for" in d for d in ctx.ui.asked[1][1])


def test_a_build_for_a_role_the_board_does_not_have_names_its_extra_roles(open_ctx, lab):
    _built(lab, "small")
    profiles.set_role("default", "desk", "node")
    profiles.set_extra_roles("default", "desk", ["probe"])
    ctx = open_ctx(True, True)
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small"))
    assert ctx.ui.asked[1][1][1] == ("familiar: desk (role node): The build small is for nexus, this board is "
                                     "node +probe.")


def test_a_port_used_by_another_program_is_refused(open_ctx, lab, monkeypatch):
    _built(lab, "small")
    monkeypatch.setattr(ports, "holders", lambda device: [ports.Holder(123, "screen", False)])
    ctx = open_ctx(True)
    with pytest.raises(FamiliarError, match="port /dev/ttyACM0 is in use by screen \\(PID 123\\): close it first"):
        actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small"))
    assert not (lab / "flashed.txt").exists()


# --- identify and the monitor --------------------------------------------------------------------------------------

READ_ID_PROJECT = '''[familiar]
format = "v1"

[[types]]
name = "ch340"
vid = "1a86"
pid = "7523"
id = "ask"
read_id = ["sh", "-c", "echo id of $0", "{port}"]
reset = ["sh", "-c", "echo reset $0 > reset.txt", "{port}"]

[[types]]
name = "esp32c6-usb"
vid = "303a"
pid = "1001"
id = "usb-serial"
reset = "rts"
'''


@pytest.fixture
def bench(monkeypatch, home):
    """A board that does not present itself (CH, type ch340 with read_id and a reset command) and the board desk
    (ESP, reset "rts"), on free ports."""
    (home / "work" / "familiar.toml").write_text(READ_ID_PROJECT)
    monkeypatch.setattr(usb, "scan", lambda: [ESP, CH])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID)})
    return home / "work"


def test_a_port_used_here_by_an_action_that_cannot_stop_is_refused(open_ctx, lab):
    _built(lab, "small")
    ctx = open_ctx(True)  # trust the project; the board is never asked about
    ctx.ui.here = [("run flash small", False)]
    with pytest.raises(FamiliarError, match="port /dev/ttyACM0 is in use here by run flash small: wait until it ends"):
        actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small", board_name="desk"))
    assert len(ctx.ui.asked) == 1 and not (lab / "flashed.txt").exists()


def test_a_monitor_here_is_told_asked_about_and_gives_the_port_up_after_a_yes(open_ctx, lab):
    _built(lab, "small")
    ctx = open_ctx(True, False)  # trust the project, then no to the board
    ctx.ui.here = [("monitor desk", True)]
    with pytest.raises(FamiliarError, match="nothing was done"):
        actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small", board_name="desk"))
    assert ctx.ui.asked[1][1][-1] == ("familiar: desk (role nexus): The port is used here by monitor desk: it will "
                                      "wait, and go on when this ends.")
    assert not hasattr(ctx.ui, "taken")  # a no: nothing is asked of it
    ctx = open_ctx(True, True)
    ctx.ui.here = [("monitor desk", True)]
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "flash", "small", board_name="desk"))
    assert ctx.ui.taken == ("/dev/ttyACM0", ["monitor desk"])
    assert "user action: monitor desk of desk (role nexus) waits for this" in _log(ctx)


def test_identify_says_what_runs_and_a_no_runs_nothing(open_ctx, bench):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="nothing was done"):
        actions.act_board.identify(ctx, "/dev/ttyUSB0")
    question, details = ctx.ui.asked[0]
    assert question == "Read the identifier of the unknown board on /dev/ttyUSB0 (QinHeng)?"
    assert details == ["familiar: this runs: sh -c 'echo id of $0' /dev/ttyUSB0",
                       "familiar: The board resets: what runs on it stops, e.g. a test or a monitor."]
    assert ctx.ui.output.getvalue() == b""


def test_identify_after_a_yes_reads_it_and_logs_a_user_action(open_ctx, bench):
    ctx = open_ctx(True)
    result, port, board_type = actions.act_board.identify(ctx, "/dev/ttyUSB0")
    assert result.status == "ok" and board_type.name == "ch340"
    assert ctx.ui.output.getvalue() == b"id of /dev/ttyUSB0\n"
    assert "user action: read the identifier of the unknown board on /dev/ttyUSB0 (QinHeng) (ch340), the board " \
           "resets" in _log(ctx)


def test_identify_needs_a_read_id(open_ctx, bench):
    with pytest.raises(UsageError, match="type 'esp32c6-usb' has no read_id"):
        actions.act_board.identify(open_ctx(), "/dev/ttyACM0")


class _Port:
    """A serial port in place of a real one: read gives nothing, so the monitor runs until its time is up."""

    def __init__(self, events):
        self.events = events

    def read(self, size):
        return b""

    def close(self):
        self.events.append("close")


@pytest.fixture
def serial_port(monkeypatch):
    """Opening, resetting and closing the port are recorded in events, in their order."""
    events = []
    monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: events.append(f"open {device}") or
                        _Port(events))
    monkeypatch.setattr(serial_monitor, "reset_rts", lambda port: events.append("reset rts"))
    return events


def test_the_monitor_never_resets_or_asks_without_reset(open_ctx, bench, serial_port):
    ctx = open_ctx()  # no answers: a question would fail
    status = actions.act_monitor.watch(ctx, board_name="desk", duration=0.2, duration_text="1s")
    assert status == "stopped" and serial_port == ["open /dev/ttyACM0", "close"]
    assert ctx.ui.notices == ["monitor of desk on /dev/ttyACM0, 115200 baud; Ctrl+C ends it",
                              "monitor: stopped after 1s (--duration)"]


def test_a_reset_is_said_and_a_no_opens_nothing(open_ctx, bench, serial_port):
    ctx = open_ctx(False)
    with pytest.raises(FamiliarError, match="nothing was done"):
        actions.act_monitor.watch(ctx, board_name="desk", reset=True, duration=0.2)
    assert ctx.ui.asked[0][0] == "Monitor with a reset on desk?"
    assert "restarts the board right after it opens the port" in ctx.ui.asked[0][1][0]
    assert serial_port == []


def test_a_reset_with_rts_comes_after_the_port_is_open(open_ctx, bench, serial_port):
    ctx = open_ctx(True)
    actions.act_monitor.watch(ctx, board_name="desk", reset=True, duration=0.2)
    assert serial_port == ["open /dev/ttyACM0", "reset rts", "close"]
    assert "user action: reset of desk for the monitor" in _log(ctx) and ESP_ID not in _log(ctx)


def test_a_reset_with_a_command_comes_before_the_port_is_open(open_ctx, bench, serial_port):
    ctx = open_ctx(True)
    actions.act_monitor.watch(ctx, port="/dev/ttyUSB0", reset=True, duration=0.2)
    assert (bench / "reset.txt").read_text() == "reset /dev/ttyUSB0\n" and serial_port[0] == "open /dev/ttyUSB0"


def test_a_board_that_goes_away_ends_the_monitor(open_ctx, bench, monkeypatch, serial_port):
    monkeypatch.setattr(serial_monitor, "run", lambda *args: "disconnected")
    ctx = open_ctx()
    assert actions.act_monitor.watch(ctx, board_name="desk") == "disconnected"
    assert ctx.ui.notices[-1] == "monitor: desk went away (disconnected)"


class _Leaving(_Port):
    """A port of a board that writes the pieces, then goes away."""

    def __init__(self, events, *pieces):
        super().__init__(events)
        self.pieces = list(pieces)

    def read(self, size):
        if not self.pieces:
            raise serial.SerialException("the device went away")
        return self.pieces.pop(0)


@pytest.fixture
def leaves(bench, monkeypatch, serial_port):
    """leaves(*looks, port=ESP): the board on port writes "one" and goes away; each look for it finds the ports of the
    next one of looks (the last one stays). When it is back, it writes "two" and goes away no more."""
    def make(*looks, port=ESP):
        looks = [[port], *looks]  # the first: the board is chosen
        monkeypatch.setattr(usb, "scan", lambda: looks.pop(0) if len(looks) > 1 else looks[0])
        back = _Leaving(serial_port, b"two\n")
        back.read = lambda size: back.pieces.pop(0) if back.pieces else b""
        opened = [_Leaving(serial_port, b"one\n"), back]
        monkeypatch.setattr(serial_monitor, "open_port",
                            lambda device, baud: serial_port.append(f"open {device}") or opened.pop(0))
        return serial_port
    return make


def test_with_reconnect_the_monitor_goes_on_when_the_board_is_back_on_another_port(open_ctx, leaves, home):
    events = leaves([], [CH], [CH, replace(ESP, device="/dev/ttyACM1")])  # another board is not taken for it
    ctx, saved = open_ctx(), home / "out.log"
    status = actions.act_monitor.watch(ctx, board_name="desk", reconnect="", save=str(saved), duration=1,
                                       duration_text="1s")
    assert status == "stopped" and ctx.ui.output.getvalue() == b"one\ntwo\n"
    assert events == ["open /dev/ttyACM0", "close", "open /dev/ttyACM1", "close"]
    lines = [line.split(" ", 1)[1] for line in saved.read_text().splitlines()]
    assert lines[:2] == ["one", "--- familiar: the board went away ---"] and lines[3] == "two"
    assert lines[2].startswith("--- familiar: connected again after ")
    assert "monitor: desk went away: waiting for it (Ctrl+C ends it)" in ctx.ui.notices
    assert any(n.startswith("monitor: desk is connected again on /dev/ttyACM1, after ") for n in ctx.ui.notices)
    assert [e["result"] for e in actions.act_history.show(ctx, "desk")] == ["stopped"]  # one monitor, not two
    assert ESP_ID not in _log(ctx) and ESP_ID not in saved.read_text()


def test_the_wait_has_an_end_when_the_user_gives_one(open_ctx, leaves):
    leaves([])
    ctx = open_ctx()
    assert actions.act_monitor.watch(ctx, board_name="desk", reconnect="1s") == "disconnected"
    assert "waiting for it, at most 1s" in ctx.ui.notices[-2]
    assert ctx.ui.notices[-1] == "monitor: desk did not come back within 1s"


def test_the_end_of_the_wait_may_come_from_the_configuration(open_ctx, leaves):
    leaves([])
    ctx = open_ctx()
    ctx.reconnect = "1s"
    assert actions.act_monitor.watch(ctx, board_name="desk", reconnect="") == "disconnected"
    assert ctx.ui.notices[-1] == "monitor: desk did not come back within 1s"


def test_the_monitor_does_not_take_a_port_that_something_else_uses(open_ctx, leaves, monkeypatch):
    events = leaves([ESP])
    looks = [[]]  # free when the monitor starts, then in use
    monkeypatch.setattr(ports, "holders", lambda device: looks.pop() if looks else [ports.Holder(7, "esptool", False)])
    ctx = open_ctx()
    assert actions.act_monitor.watch(ctx, board_name="desk", reconnect="1s") == "disconnected"
    assert ctx.ui.notices[-1] == ("monitor: desk did not come back within 1s: port /dev/ttyACM0 is in use by esptool")
    assert events.count("open /dev/ttyACM0") == 1


def test_the_duration_and_a_stop_end_also_the_wait(open_ctx, leaves):
    leaves([])
    ctx = open_ctx()
    status = actions.act_monitor.watch(ctx, board_name="desk", reconnect="", duration=0.5, duration_text="1s")
    assert status == "stopped"
    leaves([])
    threading.Timer(0.3, ctx.ui.stop.set).start()
    assert actions.act_monitor.watch(ctx, board_name="desk", reconnect="") == "interrupted"


def test_a_board_that_does_not_present_itself_is_found_by_its_port_and_the_user_is_told(open_ctx, leaves):
    events = leaves([], [ESP], [CH], port=CH)
    ctx = open_ctx()
    actions.act_monitor.watch(ctx, port="/dev/ttyUSB0", reconnect="", duration=1, duration_text="1s")
    assert events == ["open /dev/ttyUSB0", "close", "open /dev/ttyUSB0", "close"]
    assert any("any board on /dev/ttyUSB0 is taken for it" in notice for notice in ctx.ui.notices)


def test_a_monitor_gives_its_port_to_another_action_and_goes_on_after_it(open_ctx, leaves, home):
    events = leaves([ESP])
    ctx, saved = open_ctx(), home / "out.log"
    ctx.ui.pause.set()  # before the board writes: "one" comes to nobody
    ctx.ui.others = ["run flash"] * 15  # longer than the limit: it does not run meanwhile
    status = actions.act_monitor.watch(ctx, board_name="desk", reconnect="1s", save=str(saved), duration=2,
                                       duration_text="2s")
    assert status == "stopped" and ctx.ui.output.getvalue() == b"two\n" and not ctx.ui.pause.is_set()
    assert events == ["open /dev/ttyACM0", "close", "open /dev/ttyACM0", "close"]
    assert ("monitor: desk: the port is given to run flash; the monitor goes on when that ends (Ctrl+C ends it)"
            in ctx.ui.notices)
    assert "--- familiar: the port is given to run flash ---" in saved.read_text()


def test_without_reconnect_the_monitor_keeps_its_port(open_ctx, bench, serial_port):
    ctx = open_ctx()
    ctx.ui.pause.set()
    assert actions.act_monitor.watch(ctx, board_name="desk", duration=0.2, duration_text="1s") == "stopped"


def test_the_speed_must_be_positive(open_ctx, bench):
    with pytest.raises(UsageError, match="--baud must be a positive number"):
        actions.act_monitor.watch(open_ctx(), board_name="desk", baud=0)


def test_a_run_stopped_from_the_view_is_interrupted_and_told(open_ctx, lab):
    (lab / "familiar.toml").write_text(RUN_PROJECT + '\n[[commands]]\nname = "long"\nrun = ["sleep", "30"]\n')
    ctx = open_ctx(True)
    threading.Timer(0.3, ctx.ui.stop.set).start()
    result = actions.act_run.run(ctx, actions.act_run.plan(ctx, "long"))
    assert result.status == "interrupted" and ctx.ui.notices[-1].startswith("long: stopped")
    assert "run: long: stopped by the user" in _log(ctx)


def test_the_stop_is_told_with_the_key_of_the_view(open_ctx, lab):
    (lab / "familiar.toml").write_text(RUN_PROJECT + '\n[[commands]]\nname = "long"\nrun = ["sleep", "30"]\n')
    ctx = open_ctx(True)
    ctx.ui.stop_key = "s"
    ctx.ui.stop.set()
    actions.act_run.run(ctx, actions.act_run.plan(ctx, "long"))
    assert ctx.ui.notices[-1] == "long: stopped (s)" and "run: long: stopped by the user (s)" in _log(ctx)


def test_a_command_tells_its_group_its_steps_and_where_its_paths_are(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(
        '[familiar]\nformat = "v1"\n\n[paths]\nscripts = "tools"\n\n'
        '[[commands]]\nname = "check"\ngroup = "checks"\nrun = ["{scripts}/check.sh", "{builds}"]\n')
    (home / "work" / "tools").mkdir()
    data = actions.act_run.command(open_ctx(), "check")
    assert data["group"] == "checks" and data["steps"] == ["'{scripts}/check.sh' '{builds}'"]
    assert data["paths"] == [
        {"name": "scripts", "path": str(home / "work" / "tools"), "from": "project", "exists": True},
        {"name": "builds", "path": str(home / "work" / "build"), "from": "default", "exists": False}]


def test_grouped_keeps_the_order_of_the_groups_and_puts_the_commands_without_one_last():
    rows = [{"name": "a", "group": None}, {"name": "b", "group": "x"}, {"name": "c", "group": "other"}]
    assert [(g, [r["name"] for r in found]) for g, found in actions.act_run.grouped(rows)] == [
        ("x", ["b"]), ("other", ["a", "c"])]
    assert actions.act_run.grouped(rows[:1]) == [(None, rows[:1])]
    assert actions.act_run.grouped([]) == []
