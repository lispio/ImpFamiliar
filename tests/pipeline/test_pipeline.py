# SPDX-License-Identifier: Apache-2.0
"""The pipelines: what may be in one, what it would run on which boards, and a new one."""

import json
from dataclasses import replace

import pytest

from familiar import actions
from familiar.boards import inventory, usb
from familiar.project import loading
from familiar.common.errors import (EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE, ConfigError, FamiliarError,
                                    UsageError)
from familiar.config import profiles, trust

from pipeline_helpers import (DESK, FULL, GROUP, HEAD, LAB, SHELF, UART, cli, output, plan, run_it, trusted,
                              write)


def test_the_list_shows_the_steps(capfd, lab):
    code, out, err = cli(capfd, "pipeline", "list")
    assert code == EXIT_OK
    assert out == "check  the whole check  (test, build small, flash small, monitor, script report)\n"
    assert json.loads(cli(capfd, "--json", "pipeline", "list")[1]) == [
        {"name": "check", "help": "the whole check",
         "steps": ["test", "build small", "flash small", "monitor", "script report"], "last_run": None}]


def test_a_project_without_pipelines(capfd, lab, home):
    (home / "work" / "familiar.toml").write_text(LAB.replace('pipelines = "pipelines.toml"\n', ""))
    assert cli(capfd, "pipeline", "list")[1].strip() == "no pipelines"
    code, out, err = cli(capfd, "pipeline", "run", "check", "--dry-run")
    assert code == EXIT_USAGE and "familiar.toml names no file of pipelines" in err


def test_a_pipeline_that_is_not_there(capfd, lab):
    code, out, err = cli(capfd, "pipeline", "run", "chek", "--dry-run")
    assert code == EXIT_USAGE and "no pipeline 'chek' in pipelines.toml (pipelines: check)" in err


def test_the_name_of_another_project_is_a_warning(capfd, lab, home):
    path = home / "work" / "pipelines.toml"
    path.write_text(FULL.replace('name = "Lab"', 'name = "Garden"'))
    warning = "pipelines.toml is of the project 'Garden', familiar.toml of 'Lab'"
    code, out, err = cli(capfd, "pipeline", "list")
    assert code == EXIT_OK and f"warning: {warning}" in err and "check" in out
    assert warning in cli(capfd, "doctor")[1]
    path.write_text(FULL)
    assert "warning" not in cli(capfd, "pipeline", "list")[2] and warning not in cli(capfd, "doctor")[1]


def test_a_dry_run_shows_every_step_with_its_boards_and_runs_nothing(capfd, lab, home):
    code, out, err = cli(capfd, "pipeline", "run", "check", "--dry-run")
    assert code == EXIT_OK
    work = home / "work"
    assert out.splitlines()[:10] == [
        f"pipeline check, 5 steps, in {work}:",
        "1. test", f"     echo test -s {work}/build/one",
        "2. build small", "     echo build small",
        "3. flash small  on role node", "     desk  /dev/ttyACM0", "       echo flash small /dev/ttyACM0",
        "     shelf  not connected: skipped",
        "4. monitor, reset, 20s, saved  on role node"]
    assert f"{work}/scripts/report.py {work}" in out.splitlines()[-1]
    assert not list(work.glob("build*")) and DESK.serial not in out


def test_a_dry_run_as_json(capfd, lab):
    data = json.loads(cli(capfd, "--json", "pipeline", "run", "check", "--dry-run")[1])
    assert data["problems"] == [] and [s["kind"] for s in data["steps"]] == ["run", "run", "run", "monitor", "script"]
    assert data["steps"][2]["boards"] == [
        {"board": "desk", "port": "/dev/ttyACM0", "steps": [["echo", "flash", "small", "/dev/ttyACM0"]],
         "warnings": []}]
    assert data["steps"][2]["role"] == "node" and data["steps"][2]["not_connected"] == ["shelf"]


def test_a_board_without_the_tools_of_a_step_is_a_warning_of_the_dry_run_not_a_problem(capfd, lab, home):
    (home / "work" / "familiar.toml").write_text(LAB.replace("board = true\n", 'board = true\ntools = ["esptool"]\n'))
    collection = inventory.load()
    collection["desk"] = replace(collection["desk"], tools=("jlink",))
    inventory.save(collection)
    data = json.loads(cli(capfd, "--json", "pipeline", "run", "check", "--dry-run")[1])
    assert data["problems"] == []
    assert data["steps"][2]["boards"][0]["warnings"] == ["This board uses jlink; flash needs esptool."]
    out = cli(capfd, "pipeline", "run", "check", "--dry-run")[1]
    assert "       warning: This board uses jlink; flash needs esptool." in out.splitlines()


def test_the_details_need_no_board(open_ctx, lab):
    lab.clear()
    data = actions.act_pipeline.listing.details(open_ctx(), "check")
    assert data["steps"][2]["steps"] == [["echo", "flash", "small", "{port}"]] and data["steps"][2]["role"] == "node"
    assert data["help"] == "the whole check" and all(step["problem"] is None for step in data["steps"])


def test_every_connected_board_with_the_role_in_the_order_of_the_collection(open_ctx, lab):
    lab.insert(0, SHELF)
    assert [b["board"] for b in plan(open_ctx())["steps"][2]["boards"]] == ["desk", "shelf"]


def test_no_board_with_the_role_is_a_problem_and_the_list_is_shown_all_the_same(capfd, lab):
    lab.clear()
    code, out, err = cli(capfd, "pipeline", "run", "check", "--dry-run")
    assert code == EXIT_FAILED and "5. script report" in out
    assert "step 3, flash small: no connected board with the role node" in err


def test_an_extra_role_counts_only_when_the_step_says_so(open_ctx, lab, home):
    profiles.set_role("default", "desk", "hub")
    profiles.set_extra_roles("default", "desk", ["node"])
    write(home, 'run = "flash", variant = "small"')
    data = plan(open_ctx())
    assert data["steps"][0]["boards"] == [] and "extra = true" in data["problems"][0]
    write(home, 'run = "flash", variant = "small", extra = true')
    data = plan(open_ctx())
    assert [b["board"] for b in data["steps"][0]["boards"]] == ["desk"] and data["problems"] == []


def test_the_role_of_the_step_goes_before_the_role_of_the_variant(open_ctx, lab, home):
    write(home, 'run = "flash", variant = "small", role = "hub"')
    assert plan(open_ctx())["steps"][0]["role"] == "hub"


def test_a_step_takes_the_role_of_its_command_when_the_variant_has_none(open_ctx, lab, home):
    write(home, 'run = "flash", variant = "plain"')
    (home / "work" / "familiar.toml").write_text(
        LAB.replace('board = true\nrun = ["echo", "flash"', 'board = true\nrole = "hub"\nrun = ["echo", "flash"'))
    assert plan(open_ctx())["steps"][0]["role"] == "hub"


def test_a_board_that_does_not_present_itself_is_asked_about_once(open_ctx, lab, home):
    profiles.set_role("default", "old", "hub")
    lab.append(UART)
    write(home, 'run = "flash", variant = "plain", role = "hub"', 'monitor = true, role = "hub"')
    ctx = open_ctx(0)
    data = plan(ctx)
    assert len(ctx.ui.asked) == 1 and ctx.ui.asked[0][1] == ["old", "none of these"]
    assert [s["boards"][0]["port"] for s in data["steps"]] == ["/dev/ttyUSB0", "/dev/ttyUSB0"]
    data = plan(open_ctx(1))
    assert data["steps"][0]["not_connected"] == ["old"] and len(data["problems"]) == 2


def test_a_board_the_pipeline_does_not_use_is_not_asked_about(open_ctx, lab):
    lab.append(UART)  # old has no role
    ctx = open_ctx()
    plan(ctx)
    assert ctx.ui.asked == []


def test_a_reset_the_board_type_does_not_have_is_a_problem(open_ctx, lab, home):
    profiles.set_role("default", "old", "hub")
    lab.append(UART)
    write(home, 'monitor = true, role = "hub", reset = true')
    assert "has no reset" in plan(open_ctx(0))["problems"][0]


def test_a_last_monitor_without_an_end_is_for_one_board(open_ctx, lab, home):
    write(home, 'monitor = true, role = "node"')
    assert plan(open_ctx())["problems"] == []
    lab.append(SHELF)
    assert "needs a duration" in plan(open_ctx())["problems"][0]


def test_a_board_with_several_ports_needs_one_set_for_the_monitor(open_ctx, lab, home):
    lab[:] = [usb.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", f"0{n * 2}", "3-6.2")
              for n in range(3)]
    nordic = inventory.Board("nordic", "nrf", "000960000001")
    inventory.save({"nordic": nordic})
    profiles.set_role("default", "nordic", "hub")
    write(home, 'monitor = true, role = "hub"')
    assert "nordic has several ports and none is set for the monitor" in plan(open_ctx())["problems"][0]
    inventory.save({"nordic": replace(nordic, monitor_port="04")})
    data = plan(open_ctx())
    assert data["problems"] == [] and data["steps"][0]["boards"][0]["port"] == "/dev/ttyACM2"


def test_the_plan_shows_probe_and_not_the_identifier(open_ctx, lab, home):
    write(home, 'run = "swd", role = "node"')
    (home / "work" / "familiar.toml").write_text(
        LAB + '\n[[commands]]\nname = "swd"\nboard = true\nrun = ["echo", "{probe}"]\n')
    data = plan(open_ctx())
    assert data["problems"] == [] and data["steps"][0]["boards"][0]["steps"] == [["echo", "{probe}"]]
    ctx = trusted(open_ctx, True)
    run_it(ctx)
    assert output(ctx) == [DESK.serial]


def test_a_step_with_probe_needs_the_main_device_of_a_board_with_a_linked_one(open_ctx, lab, home):
    inventory.save({"desk": inventory.Board("desk", "esp", DESK.serial, monitor_port="uart/00",
                                            links=(inventory.Link("uart", UART.vid, UART.pid),))})
    write(home, 'run = "swd", role = "node"')
    (home / "work" / "familiar.toml").write_text(
        LAB + '\n[[commands]]\nname = "swd"\nboard = true\nrun = ["echo", "{probe}", "{port}"]\n')
    lab.append(UART)
    ctx = trusted(open_ctx, True)
    run_it(ctx)
    assert output(ctx) == [f"{DESK.serial} {UART.device}"]
    lab.remove(DESK)
    assert "the main USB device of desk" in plan(open_ctx())["problems"][0]


def test_a_script_that_is_not_there_is_a_problem(open_ctx, lab, home):
    write(home, 'script = "gone"')
    assert "no script 'gone'" in plan(open_ctx())["problems"][0]


def test_each_file_is_trusted_on_its_own(open_ctx, lab, home):
    ctx = open_ctx(True, True)
    data, already = actions.act_config.trust(ctx)
    assert data["pipelines_file"] == str(home / "work" / "pipelines.toml") and not already
    question, shown = ctx.ui.asked[1]
    assert question == "Trust pipelines.toml and let familiar run these pipelines in profile default?"
    assert shown[1:3] == ["  check:", "    test -- -s '{builds}/one'"]
    write(home, 'run = "test"')  # only this file changed: only it is asked about, and the commands go on
    ctx = open_ctx(True)
    data = actions.act_config.check(ctx)
    assert data["project_trusted"] and not data["pipelines_trusted"]
    assert not actions.act_config.trust(ctx)[1] and len(ctx.ui.asked) == 1
    assert actions.act_config.trust(open_ctx())[1]


def test_the_configuration_check_and_the_doctor_tell_about_the_file(capfd, lab, home):
    assert f"pipelines:      {home / 'work' / 'pipelines.toml'}" in cli(capfd, "config", "check")[1]
    assert "pipelines.toml is not trusted: its pipelines ask first" in cli(capfd, "doctor")[1]


@pytest.mark.parametrize("step, message", [
    ('variant = "small"', "step 1: give one of: run"),
    ('run = "test", monitor = true', "step 1: give one of: run"),
    ('run = "deploy"', "no command 'deploy'"),
    ('run = "build"', "command 'build' needs a variant (variants: small, plain)"),
    ('run = "build", variant = "big"', "no variant 'big' (variants: small, plain)"),
    ('run = "test", variant = "small"', "command 'test' takes no variant"),
    ('run = "build", variant = "small", args = ["x"]', "args is for a command with args = true"),
    ('run = "test", args = "x"', "args is a list of arguments"),
    ('run = "test", args = ["{port}"]', "args: unknown value {port}"),
    ('run = "test", args = ["{saved}"]', "{saved} needs a step before this one with save = true"),
    ('run = "test", role = "node"', "role and extra are for a command with board = true"),
    ('run = "flash", variant = "plain"', "role is required"),
    ('run = "flash", variant = "small", role = "attic"', "no role 'attic' (roles: node, hub)"),
    ('run = "test", reset = true', "unknown key 'reset' for a step with run"),
    ('script = "report", role = "node"', "unknown key 'role' for a step with script"),
    ('monitor = false, role = "node"', "monitor must be true"),
    ('monitor = true', "role is required"),
    ('monitor = true, role = "node", duration = "20"', "duration must be a time"),
    ('monitor = true, role = "node", duration = 20', "duration must be a time"),
    ('monitor = true, role = "node", save = "file.log"', "save must be true or false"),
])
def test_a_wrong_step_is_an_error_when_the_file_is_read(home, step, message):
    write(home, step)
    with pytest.raises(ConfigError) as e:
        loading.load(home / "work" / "familiar.toml")
    assert "pipeline 'check' step 1: " in str(e.value) and message in str(e.value)


@pytest.mark.parametrize("step", ['monitor = true, role = "node"', 'run = "follow"'])
def test_what_never_ends_needs_a_duration_unless_it_is_the_last_step(home, step):
    write(home, 'run = "test"', step)
    loading.load(home / "work" / "familiar.toml")
    write(home, step, 'run = "test"')
    with pytest.raises(ConfigError, match="step 1: duration is required"):
        loading.load(home / "work" / "familiar.toml")


@pytest.mark.parametrize("text, message", [
    ('[[pipelines]]\nsteps = [{ run = "test" }]\n', "pipelines entry 1: name is required"),
    ('[[pipelines]]\nname = "x"\n', "pipeline 'x': steps is a list of steps"),
    ('[[pipelines]]\nname = "x"\nsteps = []\n', "pipeline 'x': steps is a list of steps"),
    ('[[pipelines]]\nname = "x"\nsteps = [{ run = "test" }]\nvariant = "a"\n', "unknown key 'variant'"),
    ('[[pipelines]]\nname = "x"\nsteps = [{ run = "test" }]\n' * 2, "this name is used twice"),
    ('[pipelines]\nname = "x"\n', "must be a list of entries: [[pipelines]]"),
])
def test_a_wrong_pipeline_is_an_error_when_the_file_is_read(capfd, home, text, message):
    (home / "work" / "familiar.toml").write_text(LAB)
    (home / "work" / "pipelines.toml").write_text(HEAD + "\n" + text)
    code, out, err = cli(capfd, "config", "check")
    assert code == EXIT_CONFIG and "pipelines.toml: " in err and message in err


@pytest.mark.parametrize("text, message", [
    ('[familiar]\nformat = "v1"\n', "pipelines.toml: [project]: name is required"),
    ('[familiar]\nformat = "v1"\n[project]\nname = " "\n', "pipelines.toml: [project]: name is required"),
    ('[familiar]\nformat = "v1"\n[project]\nname = "Lab"\nhelp = "x"\n', "unknown key 'help' in [project]"),
    (HEAD + '[[commands]]\nname = "x"\n', "unknown table [commands]"),
    ('[project]\nname = "Lab"\n', "not a familiar configuration"),
])
def test_a_wrong_file_is_an_error(capfd, lab, home, text, message):
    (home / "work" / "pipelines.toml").write_text(text)
    code, out, err = cli(capfd, "config", "check")
    assert code == EXIT_CONFIG and message in err


@pytest.mark.parametrize("name, message", [
    ("gone.toml", "pipelines: gone.toml: no such file"),
    ("../other.toml", "pipelines: ../other.toml is outside its folder"),
    ("/tmp/pipelines.toml", "pipelines must be a file in the folder of the project"),
    ("", "pipelines must be a file in the folder of the project"),
])
def test_the_file_must_be_in_the_folder_of_the_project(capfd, home, name, message):
    (home / "work" / "familiar.toml").write_text(LAB.replace("pipelines.toml", name))
    (home / "other.toml").write_text(HEAD)
    code, out, err = cli(capfd, "config", "check")
    assert code == EXIT_CONFIG and message in err


def test_pipelines_in_the_project_configuration_say_where_they_belong(capfd, home):
    (home / "work" / "familiar.toml").write_text(LAB + '\n[[pipelines]]\nname = "x"\n')
    code, out, err = cli(capfd, "config", "check")
    assert code == EXIT_CONFIG and 'a file of their own, named in [project]: pipelines = "pipelines.toml"' in err


@pytest.mark.parametrize("step, message", [
    ('parallel = []', "parallel is true, or a list of steps"),
    ('parallel = "yes"', "parallel is true, or a list of steps"),
    ('parallel = [{ run = "test" }], run = "test"', "unknown key 'run'"),
    ('parallel = [{ run = "deploy" }]', "parallel 1: no command 'deploy'"),
    ('parallel = [{ parallel = [{ run = "test" }] }]', "give one of: run"),
    ('parallel = [{ run = "flash", variant = "small", parallel = true }]', "there are no groups in a group"),
    ('run = "test", parallel = true', "parallel = true is for a step on boards"),
    ('run = "test", delay = 5', "delay must be a time"),
    ('parallel = [{ run = "test" }], delay = "5"', "delay must be a time"),
    ('parallel = [{ run = "test", save = true }, { run = "test", args = ["{saved}"] }]', "{saved} needs a step before"),
])
def test_a_wrong_group_is_an_error_when_the_file_is_read(home, step, message):
    write(home, step)
    with pytest.raises(ConfigError) as e:
        loading.load(home / "work" / "familiar.toml")
    assert "pipeline 'check' step 1" in str(e.value) and message in str(e.value)


def test_a_monitor_in_a_group_needs_a_duration_unless_the_group_is_the_last_step(home):
    group = 'parallel = [{ run = "test" }, { monitor = true, role = "node" }]'
    write(home, 'run = "test"', group)
    loading.load(home / "work" / "familiar.toml")
    write(home, group, 'run = "test"')
    with pytest.raises(ConfigError, match="step 1, parallel 2: duration is required"):
        loading.load(home / "work" / "familiar.toml")


def test_a_delay_of_a_group_comes_before_those_of_its_steps(home):
    write(home, 'run = "test", delay = "2m"',
          'delay = "5s", parallel = [{ run = "test" }, { run = "test", delay = "1m" }]')
    steps = loading.load(home / "work" / "familiar.toml").pipelines.by_name["check"].steps
    assert [(step.number, step.delay) for step in steps] == [(1, "2m"), (2, "5s"), (2, "65s")]


def test_the_list_and_the_dry_run_say_what_is_at_once(capfd, two, home):
    write(home, GROUP, 'run = "flash", variant = "small", parallel = true, delay = "3s"', 'run = "test"')
    assert "(flash small + flash plain, flash small, test)" in cli(capfd, "pipeline", "list")[1]
    out = cli(capfd, "pipeline", "run", "check", "--dry-run")[1].splitlines()
    assert out[0].startswith("pipeline check, 3 steps, ")
    assert [line for line in out if line[0].isdigit()] == [
        "1. flash small, at once  on role node", "1. flash plain, at once  on role hub",
        "2. flash small, at once, after 3s  on role node", "3. test"]


def test_a_board_is_in_one_step_of_a_group_only(open_ctx, two, home):
    write(home, 'parallel = [{ run = "flash", variant = "small" }, { monitor = true, role = "node", duration = "5s" }]')
    assert plan(open_ctx())["problems"] == [
        "step 1, monitor: board desk is also in flash small of the same parallel group"]


def test_saved_is_an_argument_of_its_own(home):
    write(home, 'run = "test", save = true', 'script = "report", args = ["--log={saved}"]')
    with pytest.raises(ConfigError, match="step 2: args: {saved} must be an argument of its own"):
        loading.load(home / "work" / "familiar.toml")


# --- a new pipeline ---------------------------------------------------------------------------------------------------

NEW_BUILD = '{ run = "build", variant = "small" }'
NEW_GROUP = """{ delay = "5s", parallel = [
    { run = "flash", variant = "small", extra = true }, { monitor = true, role = "hub", duration = "20s" } ] }"""


def test_a_new_pipeline_is_added_and_the_rest_of_the_file_stays(capfd, lab, home):
    path = home / "work" / "pipelines.toml"
    path.write_text(FULL + "# the end, without a new line")
    before = path.read_text()
    code, out, err = cli(capfd, "pipeline", "create", "both", "--about", 'a "quoted" [help]', "--step", NEW_BUILD,
                         "--step", NEW_GROUP, "--step", '{ run = "test", args = ["{builds}/a b", "ż\\\\"] }')
    assert code == EXIT_OK and "pipeline 'both' added" in out
    assert path.read_text().startswith(before + "\n")
    found = loading.load(home / "work" / "familiar.toml").pipelines.by_name
    assert list(found) == ["check", "both"] and found["both"].help == 'a "quoted" [help]'
    steps = found["both"].steps
    assert [(s.label(), s.number, s.parallel, s.delay) for s in steps] == [
        ("build small", 1, False, None), ("flash small", 2, True, "5s"), ("monitor", 2, True, "5s"),
        ("test", 3, False, None)]
    assert steps[1].extra and steps[2].duration == "20s" and steps[3].args == ("{builds}/a b", "ż\\")


@pytest.mark.parametrize("name, step, message", [
    ("check", NEW_BUILD, "this name is used twice"),
    ("a b", NEW_BUILD, "name is required: letters, digits, - and _"),
    ("new", '{ run = "build" }', "command 'build' needs a variant"),
    ("new", '{ run = "build", variant = "small", duration = 5 }', "duration must be a time"),
    ("new", '{ monitor = true, role = "xiao" }', "no role 'xiao'"),
    ("new", '{ pipeline = "new" }', "runs other pipelines itself"),
    ("new", "run = build", "not a step: run = build"),
    ("new", NEW_BUILD + '\nother = 1', "not a step: "),
])
def test_a_wrong_pipeline_is_not_written(capfd, lab, home, name, step, message):
    code, out, err = cli(capfd, "pipeline", "create", name, "--step", step)
    assert code == EXIT_USAGE and message in err and out == ""
    assert (home / "work" / "pipelines.toml").read_text() == FULL


def test_a_dry_run_shows_what_would_be_written(capfd, lab, home):
    code, out, err = cli(capfd, "pipeline", "create", "new", "--step", NEW_BUILD, "--dry-run")
    assert code == EXIT_OK and f"steps = [\n    {NEW_BUILD},\n]" in out
    data = json.loads(cli(capfd, "--json", "pipeline", "create", "new", "--step", NEW_BUILD, "--dry-run")[1])
    assert data["text"].startswith("\n[[pipelines]]") and not data["written"] and not data["new_file"]
    assert (home / "work" / "pipelines.toml").read_text() == FULL


# --- edit and remove -------------------------------------------------------------------------------------------------

def test_a_pipeline_is_changed_and_removed_after_a_yes(capfd, lab, home):
    path = home / "work" / "pipelines.toml"
    code, out, err = cli(capfd, "pipeline", "edit", "check", "--about", "", "--step", NEW_BUILD, "--yes")
    assert code == EXIT_OK and "pipeline 'check' changed" in out and "-help = \"the whole check\"" in err
    found = loading.load(home / "work" / "familiar.toml").pipelines.by_name["check"]
    assert found.help == "" and [s.label() for s in found.steps] == ["build small"]
    assert path.read_text().startswith(HEAD)
    code, out, err = cli(capfd, "pipeline", "remove", "check", "--yes")
    assert code == EXIT_OK and "pipeline 'check' removed" in out and path.read_text() == HEAD


def test_a_wrong_change_of_a_pipeline_is_not_written(capfd, lab, home):
    for argv, message in ((("check",), "give what changes"), (("nope", "--about", "x"), "no pipeline 'nope'"),
                          (("check", "--step", '{ run = "build" }'), "command 'build' needs a variant")):
        code, out, err = cli(capfd, "pipeline", "edit", *argv, "--yes")
        assert code == EXIT_USAGE and message in err
    assert (home / "work" / "pipelines.toml").read_text() == FULL


def test_what_runs_a_command_or_a_pipeline_that_goes_is_a_warning(capfd, lab, home):
    other = '\n[[pipelines]]\nname = "all"\nsteps = [{ pipeline = "check" }]\n'
    (home / "work" / "pipelines.toml").write_text(FULL + other)
    code, out, err = cli(capfd, "pipeline", "remove", "check", "--dry-run")
    assert code == EXIT_OK
    assert "warning: pipeline all runs it: until you change that step in pipelines.toml, familiar refuses" in err
    code, out, err = cli(capfd, "command", "remove", "build", "--dry-run")
    assert code == EXIT_OK and "warning: pipeline check runs it" in err


def test_pipelines_written_in_another_way_are_left_alone(capfd, lab, home):
    path = home / "work" / "pipelines.toml"
    text = HEAD.replace("[familiar]", f"pipelines = [{{ name = \"one\", steps = [{NEW_BUILD}] }}]\n[familiar]")
    path.write_text(text)
    code, out, err = cli(capfd, "pipeline", "create", "new", "--step", NEW_BUILD)
    assert code == EXIT_CONFIG and "add this yourself" in err and path.read_text() == text


def test_the_first_pipeline_makes_the_file_after_a_yes(open_ctx, lab, home):
    own, path = home / "work" / "familiar.toml", home / "work" / "pipelines.toml"
    without = LAB.replace('pipelines = "pipelines.toml"\n', "# a comment\n")
    own.write_text(without)
    steps = [{"run": "build", "variant": "small"}]
    with pytest.raises(UsageError, match="does not name it"):  # it is there: whose it is, familiar does not know
        actions.act_pipeline.listing.create(open_ctx(), "new", steps)
    path.unlink()
    with pytest.raises(FamiliarError, match="nothing was written"):
        actions.act_pipeline.listing.create(open_ctx(False), "new", steps)
    assert not path.exists() and own.read_text() == without
    ctx = open_ctx(True)
    assert actions.act_pipeline.listing.create(ctx, "new", steps)["new_file"]
    proj = loading.load(own)
    assert list(proj.pipelines.by_name) == ["new"] and proj.pipelines.project == "Lab"
    assert "# a comment" in own.read_text()


def test_familiar_asks_about_the_file_changed_by_a_new_pipeline(open_ctx, lab):
    ctx = trusted(open_ctx)
    assert trust.is_trusted(ctx.profile, ctx.project.pipelines.path)
    actions.act_pipeline.listing.create(ctx, "new", [{"run": "test"}])
    assert not trust.is_trusted(ctx.profile, ctx.project.pipelines.path)


def test_the_choices_for_a_step(open_ctx, lab):
    profiles.set_extra_roles("default", "desk", ["hub"])
    found = actions.act_pipeline.listing.choices(open_ctx())
    commands = {c["name"]: c for c in found["commands"]}
    assert commands["flash"]["board"] and not commands["build"]["board"] and commands["test"]["args"]
    assert commands["flash"]["variants"] == [{"name": "small", "role": "node"}, {"name": "plain", "role": None}]
    assert [s["name"] for s in found["scripts"]] == ["report.py"]
    assert [p["name"] for p in found["pipelines"]] == ["check"]
    assert [(b["name"], b["role"], b["extra_roles"], b["connected"]) for b in found["boards"]] == [
        ("desk", "node", ["hub"], True), ("shelf", "node", [], False), ("old", None, [], False)]
    assert DESK.serial not in json.dumps(found)
