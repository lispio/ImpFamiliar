# SPDX-License-Identifier: Apache-2.0
"""The history of the pipelines: what is written down after a run, and what is shown of it."""

import json
import stat

import pytest

from familiar.history import pipelines as pipeline_history
from familiar.cli.main import main
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE

PROJECT = """\
[familiar]
format = "v1"

[project]
name = "Lab"
pipelines = "pipelines.toml"

[[variants.app]]
name = "small"

[[commands]]
name = "test"
args = true
run = ["echo", "test"]

[[commands]]
name = "build"
variant = "app"
run = ["sh", "-c", "exit 3"]
"""

PIPELINES = """\
[familiar]
format = "v1"

[project]
name = "Lab"

[[pipelines]]
name = "good"
steps = [{ run = "test", args = ["a private argument"], save = true }]

[[pipelines]]
name = "bad"
steps = [{ run = "test" }, { run = "build", variant = "small" }, { run = "test" }]
"""


@pytest.fixture
def lab(home):
    (home / "work" / "familiar.toml").write_text(PROJECT)
    (home / "work" / "pipelines.toml").write_text(PIPELINES)
    return home


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def run(capfd, name):
    return cli(capfd, "pipeline", "run", name, "--yes")


def test_a_run_is_written_down_with_its_steps(capfd, lab):
    assert run(capfd, "bad")[0] == EXIT_FAILED
    found, = json.loads(cli(capfd, "--json", "pipeline", "history")[1])
    assert (found["pipeline"], found["project"], found["profile"], found["result"]) == (
        "bad", "Lab", "default", "failed")
    assert [(s["number"], s["name"], s["variant"], s["result"]) for s in found["steps"]] == [
        (1, "test", None, "ok"), (2, "build", "small", "failed"), (3, "test", None, "not run")]


def test_the_newest_first_and_the_step_that_ended_it(capfd, lab):
    run(capfd, "bad")
    run(capfd, "good")
    lines = cli(capfd, "pipeline", "history")[1].splitlines()
    assert lines[0].split()[2:5] == ["good", "ok", "0s"] and lines[0].split()[-1].startswith("run.good-")
    assert lines[1].split()[2:5] == ["bad", "failed", "0s"] and "at step 2, build small  run.bad-" in lines[1]
    assert len(cli(capfd, "pipeline", "history", "--last", "1")[1].splitlines()) == 1
    assert cli(capfd, "pipeline", "history", "good")[1].split()[2] == "good"


def test_the_list_shows_the_last_run(capfd, lab):
    run(capfd, "bad")
    good, bad = cli(capfd, "pipeline", "list")[1].splitlines()
    assert "last run" not in good and "; last run: failed, 20" in bad
    rows = json.loads(cli(capfd, "--json", "pipeline", "list")[1])
    assert rows[0]["last_run"] is None and set(rows[1]["last_run"]) == {"time", "result", "seconds"}


def test_every_line_is_flat_and_has_every_field_and_nothing_private(capfd, lab):
    run(capfd, "good")
    run(capfd, "bad")
    text = pipeline_history.path().read_text()
    rows = [json.loads(line) for line in text.splitlines()]
    assert [row["event"] for row in rows] == ["pipeline", "step", "pipeline", "step", "step", "step"]
    assert all(tuple(row) == pipeline_history.FIELDS for row in rows)
    assert not any(isinstance(value, (list, dict)) for row in rows for value in row.values())
    assert len({row["id"] for row in rows}) == 6 and len({row["run"] for row in rows}) == 2
    assert rows[1]["saved"].startswith("test-") and "/" not in rows[1]["saved"]
    assert "private" not in text and str(lab) not in text
    assert stat.S_IMODE(pipeline_history.path().stat().st_mode) == 0o600


def test_another_project_is_shown_only_with_all(capfd, lab):
    run(capfd, "good")
    for name in ("familiar.toml", "pipelines.toml"):
        path = lab / "work" / name
        path.write_text(path.read_text().replace('"Lab"', '"Garden"'))
    assert cli(capfd, "pipeline", "history")[1].strip() == "no history yet"
    assert "last run" not in cli(capfd, "pipeline", "list")[1]
    assert "Lab, profile default  run.good-" in cli(capfd, "pipeline", "history", "--all")[1]


def test_all_needs_no_project(capfd, home):
    assert cli(capfd, "pipeline", "history")[0] == EXIT_CONFIG
    code, out, err = cli(capfd, "pipeline", "history", "--all")
    assert code == EXIT_OK and out.strip() == "no history yet"


def test_a_name_that_is_not_there(capfd, lab):
    assert cli(capfd, "pipeline", "history", "good")[1].strip() == "no history of pipeline 'good' yet"
    code, out, err = cli(capfd, "pipeline", "history", "goood")
    assert code == EXIT_USAGE and "no pipeline 'goood' in the history, nor in the project" in err
    assert cli(capfd, "pipeline", "history", "--last", "0")[0] == EXIT_USAGE


def test_the_folder_of_the_history_is_the_one_of_the_boards(capfd, lab):
    (lab / "config" / "familiar").mkdir(parents=True, exist_ok=True)
    (lab / "config" / "familiar" / "config.toml").write_text(
        f'[familiar]\nformat = "v1"\n\n[history]\nfolder = "{lab / "mine"}"\n')
    run(capfd, "good")
    assert (lab / "mine" / "pipeline-history.jsonl").is_file() and not pipeline_history.path().exists()
    assert "good" in cli(capfd, "pipeline", "history")[1]


def test_a_history_that_cannot_be_written_is_a_warning(capfd, lab):
    pipeline_history.path().mkdir(parents=True)  # a folder in its place
    code, out, err = run(capfd, "good")
    assert code == EXIT_OK and "warning: the history of the pipelines cannot be written" in err
    assert cli(capfd, "pipeline", "list")[0] == EXIT_OK
    code, out, err = cli(capfd, "pipeline", "history")
    assert code == EXIT_FAILED and "the history of the pipelines cannot be read" in err


def test_lines_that_are_not_events_are_skipped_and_told_about(capfd, lab):
    run(capfd, "good")
    with pipeline_history.path().open("a") as f:
        f.write('half a li\n{"schema": 2}\n')
    code, out, err = cli(capfd, "pipeline", "history")
    assert code == EXIT_OK and out.count("\n") == 1 and "warning: 2 line(s) of" in err
