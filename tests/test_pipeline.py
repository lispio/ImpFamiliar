# SPDX-License-Identifier: Apache-2.0
"""The pipelines: what may be in one, and what it would run on which boards."""

import json

import pytest

from familiar import actions, boards, ports, profiles, project
from familiar.cli import main
from familiar.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE, ConfigError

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
    (work / "scripts" / "report.py").write_text("# makes a report\n")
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
         "steps": ["test", "build small", "flash small", "monitor", "script report"]}]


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


def test_without_dry_run_nothing_runs_yet(capfd, lab):
    code, out, err = cli(capfd, "pipeline", "run", "check")
    assert code == EXIT_USAGE and "give --dry-run" in err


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
