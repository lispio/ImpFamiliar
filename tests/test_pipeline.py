# SPDX-License-Identifier: Apache-2.0
"""The pipelines: what may be in one, and what it would run on which boards."""

import io
import json
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest

from familiar import actions, boards, history, ports, profiles, project, trust, ui
from familiar import monitor as serial_monitor
from familiar.cli import main
from familiar.errors import (EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_STOPPED, EXIT_USAGE, ConfigError,
                             FamiliarError, UsageError)

ESP = {"vid": "303a", "pid": "1001", "manufacturer": "Espressif"}
DESK = boards.Port("/dev/ttyACM0", serial="AA:00:00:00:00:01", **ESP)
SHELF = boards.Port("/dev/ttyACM1", serial="AA:00:00:00:00:02", **ESP)
UART = boards.Port("/dev/ttyUSB0", "10c4", "ea60", None, "Silicon Labs")

LAB = """\
[familiar]
format = "v1"

[project]
name = "Lab"
pipelines = "pipelines.toml"

[paths]
scripts = "{project}/scripts"

[[types]]
name = "esp"
vid = "303a"
pid = "1001"
id = "usb-serial"
reset = "rts"

[[types]]
name = "uart"
vid = "10c4"
pid = "ea60"
id = "ask"

[[roles]]
name = "node"

[[roles]]
name = "hub"

[[variants.app]]
name = "small"
role = "node"

[[variants.app]]
name = "plain"

[[commands]]
name = "test"
args = true
run = ["echo", "test"]

[[commands]]
name = "build"
variant = "app"
run = ["echo", "build", "{app.name}"]

[[commands]]
name = "flash"
variant = "app"
board = true
run = ["echo", "flash", "{app.name}", "{port}"]

[[commands]]
name = "follow"
endless = true
run = ["echo", "follow"]

[[commands]]
name = "fail"
run = ["sh", "-c", "exit 3"]

[[commands]]
name = "slow"
run = ["sleep", "30"]
"""


HEAD = '[familiar]\nformat = "v1"\n\n[project]\nname = "Lab"\n'


def pipeline(*steps):
    return HEAD + '\n[[pipelines]]\nname = "check"\nhelp = "the whole check"\nsteps = [\n' + "".join(
        f"    {{ {step} }},\n" for step in steps) + "]\n"


FULL = pipeline('run = "test", args = ["-s", "{builds}/one"]', 'run = "build", variant = "small"',
                'run = "flash", variant = "small"',
                'monitor = true, role = "node", reset = true, duration = "20s", save = true',
                'script = "report", args = ["{project}"]')


@pytest.fixture
def lab(home, monkeypatch):
    """The project; desk (node) connected, shelf (node) not; old has no role and does not present itself."""
    work = home / "work"
    (work / "familiar.toml").write_text(LAB)
    (work / "pipelines.toml").write_text(FULL)
    (work / "scripts").mkdir()
    (work / "scripts" / "report.py").write_text("# makes a report\nimport pathlib, sys\n"
                                                "pathlib.Path('report.txt').write_text('\\n'.join(sys.argv[1:]))\n")
    connected = [DESK]
    monkeypatch.setattr(boards, "scan", lambda: list(connected))
    monkeypatch.setattr(ports, "holders", lambda device: [])
    boards.save({"desk": boards.Board("desk", "esp", DESK.serial, ""),
                 "shelf": boards.Board("shelf", "esp", SHELF.serial, ""),
                 "old": boards.Board("old", "uart", "AA:00:00:00:00:03", "")})
    profiles.ensure_default()
    profiles.set_role("default", "desk", "node")
    profiles.set_role("default", "shelf", "node")
    return connected


@pytest.fixture
def two(lab):
    """desk (node) and shelf (hub), both connected."""
    lab.append(SHELF)
    profiles.set_role("default", "shelf", "hub")
    return lab


def write(home, *steps):
    (home / "work" / "familiar.toml").write_text(LAB)
    (home / "work" / "pipelines.toml").write_text(pipeline(*steps))


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def plan(ctx):
    return actions.pipeline.dry_run(ctx, actions.pipeline.plan(ctx, "check"))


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
        {"board": "desk", "port": "/dev/ttyACM0", "steps": [["echo", "flash", "small", "/dev/ttyACM0"]]}]
    assert data["steps"][2]["role"] == "node" and data["steps"][2]["not_connected"] == ["shelf"]


def test_the_details_need_no_board(open_ctx, lab):
    lab.clear()
    data = actions.pipeline.details(open_ctx(), "check")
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
    lab[:] = [boards.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", f"0{n * 2}", "3-6.2")
              for n in range(3)]
    nordic = boards.Board("nordic", "nrf", "000960000001")
    boards.save({"nordic": nordic})
    profiles.set_role("default", "nordic", "hub")
    write(home, 'monitor = true, role = "hub"')
    assert "nordic has several ports and none is set for the monitor" in plan(open_ctx())["problems"][0]
    boards.save({"nordic": replace(nordic, monitor_port="04")})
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
    boards.save({"desk": boards.Board("desk", "esp", DESK.serial, monitor_port="uart/00",
                                      links=(boards.Link("uart", UART.vid, UART.pid),))})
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
    data, already = actions.config.trust(ctx)
    assert data["pipelines_file"] == str(home / "work" / "pipelines.toml") and not already
    question, shown = ctx.ui.asked[1]
    assert question == "Trust pipelines.toml and let familiar run these pipelines in profile default?"
    assert shown[1:3] == ["  check:", "    test -- -s '{builds}/one'"]
    write(home, 'run = "test"')  # only this file changed: only it is asked about, and the commands go on
    ctx = open_ctx(True)
    data = actions.config.check(ctx)
    assert data["project_trusted"] and not data["pipelines_trusted"]
    assert not actions.config.trust(ctx)[1] and len(ctx.ui.asked) == 1
    assert actions.config.trust(open_ctx())[1]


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
        project.load(home / "work" / "familiar.toml")
    assert "pipeline 'check' step 1: " in str(e.value) and message in str(e.value)


@pytest.mark.parametrize("step", ['monitor = true, role = "node"', 'run = "follow"'])
def test_what_never_ends_needs_a_duration_unless_it_is_the_last_step(home, step):
    write(home, 'run = "test"', step)
    project.load(home / "work" / "familiar.toml")
    write(home, step, 'run = "test"')
    with pytest.raises(ConfigError, match="step 1: duration is required"):
        project.load(home / "work" / "familiar.toml")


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


GROUP = 'parallel = [{ run = "flash", variant = "small" }, { run = "flash", variant = "plain", role = "hub" }]'
MONITORS = ('parallel = [{ monitor = true, role = "node", duration = "20s", save = true }, '
            '{ monitor = true, role = "hub", duration = "20s", save = true }]')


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
        project.load(home / "work" / "familiar.toml")
    assert "pipeline 'check' step 1" in str(e.value) and message in str(e.value)


def test_a_monitor_in_a_group_needs_a_duration_unless_the_group_is_the_last_step(home):
    group = 'parallel = [{ run = "test" }, { monitor = true, role = "node" }]'
    write(home, 'run = "test"', group)
    project.load(home / "work" / "familiar.toml")
    write(home, group, 'run = "test"')
    with pytest.raises(ConfigError, match="step 1, parallel 2: duration is required"):
        project.load(home / "work" / "familiar.toml")


def test_a_delay_of_a_group_comes_before_those_of_its_steps(home):
    write(home, 'run = "test", delay = "2m"',
          'delay = "5s", parallel = [{ run = "test" }, { run = "test", delay = "1m" }]')
    steps = project.load(home / "work" / "familiar.toml").pipelines.by_name["check"].steps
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
        project.load(home / "work" / "familiar.toml")


# --- running ----------------------------------------------------------------------------------------------------

@pytest.fixture
def serial(lab, monkeypatch):
    """The monitor without a real port: it writes one line and ends as status says; opened: the ports, in order."""
    class Opened:
        def close(self):
            pass

    class Serial:
        status = "stopped"
        opened = []

    def run(port, out, save, duration, stop, pause):
        if save:
            save.write(b"a line\n")
        return Serial.status

    Serial.opened = []
    monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: Serial.opened.append(device) or Opened())
    monkeypatch.setattr(serial_monitor, "reset_rts", lambda port: Serial.opened.append("reset"))
    monkeypatch.setattr(serial_monitor, "run", run)
    return Serial


def run_it(ctx):
    return actions.pipeline.run(ctx, actions.pipeline.plan(ctx, "check"))


def trusted(open_ctx, *answers):
    """A context in which both files are trusted: the answers are for what comes after."""
    actions.config.trust(open_ctx(), yes=True)
    return open_ctx(*answers)


def ends(result):
    return [(row["number"], row["board"], row["status"]) for row in result["steps"]]


def test_the_steps_run_in_their_order_after_one_question(open_ctx, lab, home, serial):
    ctx = trusted(open_ctx, True)
    result = run_it(ctx)
    assert result["status"] == "ok"
    assert ends(result) == [(1, None, "ok"), (2, None, "ok"), (3, "desk", "ok"), (4, "desk", "ok"), (5, None, "ok")]
    assert ctx.ui.output.getvalue().decode().splitlines() == [
        f"test -s {home}/work/build/one", "build small", "flash small /dev/ttyACM0"]
    assert serial.opened == ["/dev/ttyACM0", "reset"]
    (question, details), = ctx.ui.asked
    assert question == "Run pipeline check?" and "     shelf  not connected: skipped" in details
    assert any("--reset: familiar restarts the board" in line for line in details)
    assert [n for n in ctx.ui.notices if n.startswith("[")] == [
        "[1/5] test", "[2/5] build small", "[3/5] flash small on desk", "[4/5] monitor on desk",
        "[5/5] script report"]


def test_the_history_of_the_board_names_the_pipeline(open_ctx, lab, serial):
    run_it(trusted(open_ctx, True))
    assert [(e["event"], e["board"], e["pipeline"]) for e in history.read()[0]] == [
        ("run", "desk", "check"), ("monitor", "desk", "check")]


def test_a_no_runs_nothing(open_ctx, lab, serial):
    ctx = trusted(open_ctx, False)
    with pytest.raises(FamiliarError, match="nothing was done"):
        run_it(ctx)
    assert ctx.ui.output.getvalue() == b"" and serial.opened == []


def test_both_files_must_be_trusted(open_ctx, lab, serial):
    ctx = open_ctx(True, False)
    with pytest.raises(FamiliarError, match="pipelines.toml is not trusted: nothing was run"):
        run_it(ctx)
    assert ctx.ui.output.getvalue() == b""


def test_a_problem_found_before_the_start_runs_nothing(open_ctx, lab, serial):
    ctx = trusted(open_ctx)
    lab.clear()
    with pytest.raises(FamiliarError, match="did not start: step 3, flash small: no connected board"):
        run_it(ctx)
    assert ctx.ui.output.getvalue() == b""


def test_without_a_board_there_is_no_question(open_ctx, lab, home):
    write(home, 'run = "test"', 'run = "build", variant = "small"')
    ctx = trusted(open_ctx)
    assert run_it(ctx)["status"] == "ok" and ctx.ui.asked == []


def test_the_first_step_that_fails_ends_it(capfd, lab, home):
    write(home, 'run = "test"', 'run = "fail"', 'run = "build", variant = "small"')
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes")
    assert code == EXIT_FAILED and "build small" not in out.split("pipeline check: failed")[0]
    lines = [line.split() for line in out[out.index("pipeline check: failed"):].splitlines()]
    assert lines[1][:3] == ["1.", "test", "ok"] and lines[2][:3] == ["2.", "fail", "failed"]
    assert lines[3] == ["3.", "build", "small", "not", "run"]


def test_an_error_of_a_step_is_told_and_the_summary_is_shown(open_ctx, lab, home, serial, monkeypatch):
    def gone(device, baud):
        raise FamiliarError("cannot be opened")

    monkeypatch.setattr(serial_monitor, "open_port", gone)
    ctx = trusted(open_ctx, True)
    result = run_it(ctx)
    assert result["status"] == "failed" and ends(result)[3:] == [(4, "desk", "failed"), (5, None, "not run")]
    assert "monitor on desk: cannot be opened" in ctx.ui.notices


def test_a_step_longer_than_its_duration_is_stopped_and_ends_it(capfd, lab, home):
    write(home, 'run = "slow", duration = "1s"', 'run = "test"')
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes")
    assert code == EXIT_STOPPED and "pipeline check: stopped" in out and "not run" in out


def test_the_user_ends_the_last_monitor_and_that_is_well(open_ctx, lab, home, serial):
    serial.status = "interrupted"
    write(home, 'monitor = true, role = "node"')
    assert run_it(trusted(open_ctx, True))["status"] == "ok"
    write(home, 'monitor = true, role = "node", duration = "20s"')  # this one has an end of its own
    assert run_it(trusted(open_ctx, True))["status"] == "interrupted"


def test_a_board_that_goes_away_in_the_monitor_is_a_failure(open_ctx, lab, home, serial):
    serial.status = "disconnected"
    write(home, 'monitor = true, role = "node"')
    result = run_it(trusted(open_ctx, True))
    assert result["status"] == "failed" and ends(result) == [(1, "desk", "disconnected")]


def test_a_script_gets_the_files_saved_by_the_last_step_that_saves(open_ctx, lab, home, serial):
    lab.append(SHELF)
    write(home, 'run = "test", save = true',
          'monitor = true, role = "node", duration = "20s", save = true', 'run = "test"',
          'script = "report", args = ["first", "{saved}"]')
    ctx = trusted(open_ctx, True)
    result = run_it(ctx)
    saved = [row["saved"] for row in result["steps"] if row["kind"] == "monitor"]
    assert len(saved) == 2 and "monitor-desk-" in saved[0] and "monitor-shelf-" in saved[1]
    assert (home / "work" / "report.txt").read_text().splitlines() == ["first", *saved]


def test_a_dry_run_leaves_saved_as_it_is(open_ctx, lab, home):
    write(home, 'run = "test", save = true', 'script = "report", args = ["{saved}"]')
    assert plan(open_ctx())["steps"][1]["steps"][0][-1] == "{saved}"


def test_a_board_is_found_again_on_another_port(open_ctx, lab, home, serial):
    write(home, 'run = "flash", variant = "small"', 'monitor = true, role = "node", duration = "1s"')
    ctx = trusted(open_ctx, True)
    planned = actions.pipeline.plan(ctx, "check")
    lab[:] = [boards.Port("/dev/ttyACM7", serial=DESK.serial, **ESP)]
    assert actions.pipeline.run(ctx, planned)["status"] == "ok"
    assert b"flash small /dev/ttyACM7" in ctx.ui.output.getvalue() and serial.opened == ["/dev/ttyACM7"]


def test_a_board_that_does_not_come_back_fails_its_step(open_ctx, lab, home, serial, monkeypatch):
    monkeypatch.setattr(actions.pipeline, "PORT_WAIT_S", 0)
    ctx = trusted(open_ctx, True)
    planned = actions.pipeline.plan(ctx, "check")
    lab.clear()
    result = actions.pipeline.run(ctx, planned)
    assert ends(result)[2] == (3, "desk", "failed")
    assert "flash small on desk: board desk is not connected any more" in ctx.ui.notices


def test_a_familiar_monitor_on_the_port_is_told_about_and_stopped_at_its_step(open_ctx, lab, home, serial, monkeypatch):
    holders, stopped = [ports.Holder(123, "familiar", True)], []
    monkeypatch.setattr(ports, "holders", lambda device: list(holders))
    monkeypatch.setattr(ports, "stop", lambda holder: stopped.append(holders.pop().pid) or True)
    ctx = trusted(open_ctx, True)
    assert run_it(ctx)["status"] == "ok" and stopped == [123]
    assert any("familiar monitor (PID 123)" in line for line in ctx.ui.asked[0][1])


def test_json_has_stdout_for_itself(capfd, lab, home):
    write(home, 'run = "test"', 'run = "build", variant = "small"')
    code, out, err = cli(capfd, "--json", "pipeline", "run", "check", "--yes")
    data = json.loads(out)
    assert code == EXIT_OK and data["status"] == "ok" and [s["name"] for s in data["steps"]] == ["test", "build"]
    assert "build small" in err


# --- a pipeline that runs others ----------------------------------------------------------------------------------

def entry(name, *steps):
    return f'\n[[pipelines]]\nname = "{name}"\nsteps = [\n' + "".join(f"    {{ {s} }},\n" for s in steps) + "]\n"


def write_all(home, *entries, lab=LAB):
    """check, the first of entries, and the pipelines it runs."""
    (home / "work" / "familiar.toml").write_text(lab)
    (home / "work" / "pipelines.toml").write_text(HEAD + "".join(entries))


LANES = 'parallel = [{ pipeline = "master" }, { pipeline = "sensor" }]'


@pytest.mark.parametrize("entries, message", [
    ([entry("check", 'pipeline = "gone"')], "step 1: no pipeline 'gone' (pipelines: check)"),
    ([entry("check", 'pipeline = "check"')], "step 1: pipeline 'check' runs other pipelines itself"),
    ([entry("check", 'pipeline = "a"'), entry("a", 'pipeline = "b"'), entry("b", 'run = "test"')],
     "pipeline 'check' step 1: pipeline 'a' runs other pipelines itself"),
    ([entry("check", 'pipeline = "a"', 'run = "test"'), entry("a", 'monitor = true, role = "node"')],
     "step 1: pipeline 'a' never ends by itself"),
    ([entry("check", 'pipeline = "a", save = true'), entry("a", 'run = "test"')], "unknown key 'save'"),
    ([entry("check", 'pipeline = "a"', 'script = "report", args = ["{saved}"]'), entry("a", 'run = "test"')],
     "step 2: args: {saved} needs a step before"),
])
def test_a_wrong_pipeline_in_a_pipeline_is_an_error_when_the_file_is_read(home, entries, message):
    write_all(home, *entries)
    with pytest.raises(ConfigError) as e:
        project.load(home / "work" / "familiar.toml")
    assert message in str(e.value)


def test_each_lane_goes_on_its_own_after_one_question_and_the_next_step_gets_all_the_files(open_ctx, two, home, serial):
    write_all(home, entry("check", LANES, 'script = "report", args = ["{saved}"]'),
              entry("master", 'run = "flash", variant = "plain", role = "hub"',
                    'monitor = true, role = "hub", duration = "20s", save = true'),
              entry("sensor", 'run = "flash", variant = "small"',
                    'monitor = true, role = "node", duration = "20s", save = true', 'run = "test"'))
    ctx = trusted(open_ctx, True)
    result = run_it(ctx)
    assert ends(result) == [(1, None, "ok"), (1, None, "ok"), (2, None, "ok")]
    lanes = [row["inner"] for row in result["steps"][:2]]
    assert [[(row["number"], row["board"], row["status"]) for row in lane] for lane in lanes] == [
        [(1, "shelf", "ok"), (2, "shelf", "ok")], [(1, "desk", "ok"), (2, "desk", "ok"), (3, None, "ok")]]
    assert (home / "work" / "report.txt").read_text().splitlines() == [lane[1]["saved"] for lane in lanes]
    (question, details), = ctx.ui.asked
    assert "1. pipeline master, at once" in details and "   1.1. flash plain  on role hub" in details
    assert "master | [1.1/2] flash plain on shelf" in ctx.ui.notices
    assert "   1.3. test" in [line[2:14] for line in actions.pipeline.summary(result)]


def test_a_lane_that_fails_does_not_stop_the_other_one(open_ctx, lab, home):
    write_all(home, entry("check", LANES, 'run = "test"'), entry("master", 'run = "fail"', 'run = "test"'),
              entry("sensor", 'run = "test", delay = "1s"', 'run = "test"'))
    result = run_it(trusted(open_ctx))
    assert result["status"] == "failed" and ends(result) == [(1, None, "failed"), (1, None, "ok"), (2, None, "not run")]
    assert [row["status"] for row in result["steps"][0]["inner"]] == ["failed", "not run"]


def test_two_lanes_never_save_to_the_same_file(open_ctx, lab, home):
    write_all(home, entry("check", LANES), entry("master", 'run = "test", args = ["a"], save = true'),
              entry("sensor", 'run = "test", args = ["b"], save = true'))
    result = run_it(trusted(open_ctx))
    files = [row["inner"][0]["saved"] for row in result["steps"]]
    assert result["status"] == "ok" and [Path(f).read_text().split()[-1] for f in files] == ["a", "b"]


def test_two_lanes_on_the_same_board_are_a_problem(capfd, lab, home):
    write_all(home, entry("check", LANES), entry("master", 'run = "flash", variant = "small"'),
              entry("sensor", 'run = "test"', 'monitor = true, role = "node", duration = "5s"'))
    code, out, err = cli(capfd, "pipeline", "run", "check", "--dry-run")
    problem = "board desk is also in pipeline master of the same parallel group"
    assert code == EXIT_FAILED and f"     problem: {problem}" in out.splitlines()
    assert f"step 1, pipeline sensor: {problem}" in err


def test_a_problem_in_a_pipeline_is_shown_at_its_step(capfd, lab, home):
    write_all(home, entry("check", 'pipeline = "master"'), entry("master", 'run = "test"', 'script = "gone"'))
    code, out, err = cli(capfd, "pipeline", "run", "check", "--dry-run")
    assert code == EXIT_FAILED and out.count("problem: ") == 1 and "        problem: no script 'gone'" in out
    assert "step 1, pipeline master: step 2, script gone: no script 'gone'" in err


def test_the_history_has_a_run_of_each_pipeline_and_joins_them(open_ctx, lab, home):
    write_all(home, entry("check", 'pipeline = "master"', 'run = "test"'), entry("master", 'run = "test"'))
    run_it(trusted(open_ctx))
    check, master = actions.pipeline_history.show(open_ctx())
    assert (check["pipeline"], master["pipeline"]) == ("check", "master")
    assert check["parent"] is None and master["parent"] == check["run"]
    assert [(step["kind"], step["name"]) for step in check["steps"]] == [("pipeline", "master"), ("run", "test")]


def test_the_details_show_the_steps_of_the_pipelines_it_runs(open_ctx, lab, home):
    write_all(home, entry("check", 'pipeline = "master"', 'run = "test"'), entry("master", 'run = "test"'))
    steps = actions.pipeline.details(open_ctx(), "check")["steps"]
    assert [(place, row["kind"]) for place, row in actions.pipeline.numbered(steps)] == [
        ("1", "pipeline"), ("1.1", "run"), ("2", "run")]


# --- at once ----------------------------------------------------------------------------------------------------

MEET = LAB + """
[[commands]]
name = "meet"
board = true
run = ["sh", "-c", "touch here-$0; while [ $(ls here-* | wc -l) -lt 2 ]; do sleep 0.05; done; echo met", "{board}"]

[[commands]]
name = "one-fails"
board = true
run = ["sh", "-c", "test $0 = shelf || exit 3; sleep 0.5; echo finished", "{board}"]

[[commands]]
name = "hold"
board = true
run = ["sh", "-c", "echo holds; sleep 30"]
"""


def write_meet(home, *steps):
    """Commands that show whether they work at once: each "meet" waits until the other one is there."""
    write(home, *steps)
    (home / "work" / "familiar.toml").write_text(MEET)


def output(ctx):
    return ctx.ui.output.getvalue().decode().splitlines()


def test_a_parallel_step_works_on_all_its_boards_at_once(open_ctx, lab, home):
    lab.append(SHELF)
    write_meet(home, 'run = "meet", role = "node", parallel = true, duration = "20s"', 'run = "test"')
    ctx = trusted(open_ctx, True)
    result = run_it(ctx)
    assert ends(result) == [(1, "desk", "ok"), (1, "shelf", "ok"), (2, None, "ok")] and len(ctx.ui.asked) == 1
    assert sorted(output(ctx)[:2]) == ["desk  | met", "shelf | met"] and output(ctx)[2:] == ["test"]
    assert "desk  | [1/2] meet on desk" in ctx.ui.notices and "[2/2] test" in ctx.ui.notices


def test_the_steps_of_a_group_work_at_once_and_the_next_one_after_them(open_ctx, two, home, serial):
    write(home, GROUP, MONITORS, 'script = "report", args = ["{saved}"]')
    result = run_it(trusted(open_ctx, True))
    assert ends(result) == [(1, "desk", "ok"), (1, "shelf", "ok"), (2, "desk", "ok"), (2, "shelf", "ok"),
                            (3, None, "ok")]
    saved = [row["saved"] for row in result["steps"] if row["kind"] == "monitor"]
    assert (home / "work" / "report.txt").read_text().splitlines() == saved and len(set(saved)) == 2
    [run] = actions.pipeline_history.show(open_ctx())
    assert [step["number"] for step in run["steps"]] == [1, 1, 2, 2, 3]


def test_a_board_alone_in_its_step_needs_no_name_before_its_lines(open_ctx, lab, home):
    write(home, 'run = "flash", variant = "small", parallel = true')
    ctx = trusted(open_ctx, True)
    run_it(ctx)
    assert output(ctx) == ["flash small /dev/ttyACM0"]


def test_one_that_fails_does_not_stop_the_others_and_ends_the_pipeline(open_ctx, lab, home):
    lab.append(SHELF)
    write_meet(home, 'run = "one-fails", role = "node", parallel = true', 'run = "test"')
    ctx = trusted(open_ctx, True)
    result = run_it(ctx)
    assert result["status"] == "failed" and output(ctx) == ["shelf | finished"]
    assert ends(result) == [(1, "desk", "failed"), (1, "shelf", "ok"), (2, None, "not run")]


def test_a_stop_ends_all_of_them(open_ctx, lab, home):
    lab.append(SHELF)
    write_meet(home, 'run = "hold", role = "node", parallel = true', 'run = "test"')
    ctx = trusted(open_ctx, True)
    threading.Timer(0.5, ctx.ui.stop.set).start()
    result = run_it(ctx)
    assert result["status"] == "interrupted"
    assert ends(result) == [(1, "desk", "interrupted"), (1, "shelf", "interrupted"), (2, None, "not run")]


def test_two_steps_of_a_group_with_the_same_name_have_files_of_their_own(open_ctx, lab, home):
    write(home, 'parallel = [{ run = "test", args = ["a"], save = true }, { run = "test", args = ["b"], save = true }]')
    result = run_it(trusted(open_ctx))
    texts = [Path(row["saved"]).read_text().split()[-1] for row in result["steps"]]
    assert result["status"] == "ok" and texts == ["a", "b"]


def test_the_user_ends_the_last_monitors_of_several_boards(open_ctx, lab, home, serial):
    serial.status = "interrupted"
    lab.append(SHELF)
    write(home, 'monitor = true, role = "node", parallel = true')
    assert run_it(trusted(open_ctx, True))["status"] == "ok"


def test_a_delay_is_told_and_waited_for_once(open_ctx, lab, home):
    lab.append(SHELF)
    write(home, 'run = "flash", variant = "small", delay = "1s"')
    ctx, started = trusted(open_ctx, True), time.monotonic()
    assert run_it(ctx)["status"] == "ok" and 1 <= time.monotonic() - started < 2
    assert ctx.ui.notices[:2] == ["waiting 1s before flash small on desk", "[1/1] flash small on desk"]
    assert len([notice for notice in ctx.ui.notices if notice.startswith("waiting")]) == 1


def test_a_stop_ends_a_delay(open_ctx, lab, home):
    write(home, 'run = "test", delay = "1m"', 'run = "test"')
    ctx = trusted(open_ctx)
    threading.Timer(0.3, ctx.ui.stop.set).start()
    result = run_it(ctx)
    assert result["status"] == "interrupted" and output(ctx) == []


def test_lines_at_once_are_whole_and_a_progress_is_its_last_state():
    out = io.BytesIO()
    part = ui.PartUi(type("View", (), {"output": out, "stop": None, "stop_key": "s"})(), "desk", threading.Lock())
    part.output.write(b"10%\r50%\r100%\r\nhalf a ")
    assert out.getvalue() == b"desk | 100%\n"
    part.output.write(b"line\nno end")
    part.output.close()
    assert out.getvalue() == b"desk | 100%\ndesk | half a line\ndesk | no end\n"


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
    found = project.load(home / "work" / "familiar.toml").pipelines.by_name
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
        actions.pipeline.create(open_ctx(), "new", steps)
    path.unlink()
    with pytest.raises(FamiliarError, match="nothing was written"):
        actions.pipeline.create(open_ctx(False), "new", steps)
    assert not path.exists() and own.read_text() == without
    ctx = open_ctx(True)
    assert actions.pipeline.create(ctx, "new", steps)["new_file"]
    proj = project.load(own)
    assert list(proj.pipelines.by_name) == ["new"] and proj.pipelines.project == "Lab"
    assert "# a comment" in own.read_text()


def test_familiar_asks_about_the_file_changed_by_a_new_pipeline(open_ctx, lab):
    ctx = trusted(open_ctx)
    assert trust.is_trusted(ctx.profile, ctx.project.pipelines.path)
    actions.pipeline.create(ctx, "new", [{"run": "test"}])
    assert not trust.is_trusted(ctx.profile, ctx.project.pipelines.path)


def test_the_choices_for_a_step(open_ctx, lab):
    profiles.set_extra_roles("default", "desk", ["hub"])
    found = actions.pipeline.choices(open_ctx())
    commands = {c["name"]: c for c in found["commands"]}
    assert commands["flash"]["board"] and not commands["build"]["board"] and commands["test"]["args"]
    assert commands["flash"]["variants"] == [{"name": "small", "role": "node"}, {"name": "plain", "role": None}]
    assert [s["name"] for s in found["scripts"]] == ["report.py"]
    assert [p["name"] for p in found["pipelines"]] == ["check"]
    assert [(b["name"], b["role"], b["extra_roles"], b["connected"]) for b in found["boards"]] == [
        ("desk", "node", ["hub"], True), ("shelf", "node", [], False), ("old", None, [], False)]
    assert DESK.serial not in json.dumps(found)
