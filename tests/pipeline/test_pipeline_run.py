# SPDX-License-Identifier: Apache-2.0
"""Running a pipeline: its steps one after another, a pipeline that runs others, what works at once."""

import io
import json
import threading
import time
from pathlib import Path

import pytest

from familiar import actions
from familiar.history import board_history
from familiar.project import loading
from familiar.boards import monitor as serial_monitor, ports, usb
from familiar.common import ui
from familiar.common.errors import EXIT_FAILED, EXIT_OK, EXIT_STOPPED, ConfigError, FamiliarError

from pipeline_helpers import (DESK, ESP, GROUP, HEAD, LAB, SHELF, cli, output, plan, run_it, trusted, write)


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
    assert [(e["event"], e["board"], e["pipeline"]) for e in board_history.read()[0]] == [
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
    planned = actions.act_pipeline.planning.plan(ctx, "check")
    lab[:] = [usb.Port("/dev/ttyACM7", serial=DESK.serial, **ESP)]
    assert actions.act_pipeline.execution.run(ctx, planned)["status"] == "ok"
    assert b"flash small /dev/ttyACM7" in ctx.ui.output.getvalue() and serial.opened == ["/dev/ttyACM7"]


def test_a_board_that_does_not_come_back_fails_its_step(open_ctx, lab, home, serial, monkeypatch):
    monkeypatch.setattr(actions.act_pipeline.execution, "PORT_WAIT_S", 0)
    ctx = trusted(open_ctx, True)
    planned = actions.act_pipeline.planning.plan(ctx, "check")
    lab.clear()
    result = actions.act_pipeline.execution.run(ctx, planned)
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
        loading.load(home / "work" / "familiar.toml")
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
    assert "   1.3. test" in [line[2:14] for line in actions.act_pipeline.execution.summary(result)]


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
    check, master = actions.act_pipeline_history.show(open_ctx())
    assert (check["pipeline"], master["pipeline"]) == ("check", "master")
    assert check["parent"] is None and master["parent"] == check["run"]
    assert [(step["kind"], step["name"]) for step in check["steps"]] == [("pipeline", "master"), ("run", "test")]


def test_the_details_show_the_steps_of_the_pipelines_it_runs(open_ctx, lab, home):
    write_all(home, entry("check", 'pipeline = "master"', 'run = "test"'), entry("master", 'run = "test"'))
    steps = actions.act_pipeline.listing.details(open_ctx(), "check")["steps"]
    assert [(place, row["kind"]) for place, row in actions.act_pipeline.planning.numbered(steps)] == [
        ("1", "pipeline"), ("1.1", "run"), ("2", "run")]


# --- at once ----------------------------------------------------------------------------------------------------

MONITORS = ('parallel = [{ monitor = true, role = "node", duration = "20s", save = true }, '
            '{ monitor = true, role = "hub", duration = "20s", save = true }]')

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
    [run] = actions.act_pipeline_history.show(open_ctx())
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
