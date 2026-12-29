# SPDX-License-Identifier: Apache-2.0
"""The runs of the pipelines in the archive: the folder of a run, its run.json, the builds of its steps and the logs
of the others."""

import json
import re
import stat

import pytest

from familiar.actions import act_pipeline_archive
from familiar.archive import store
from familiar.cli.main import main
from familiar.common import log
from familiar.common.errors import EXIT_FAILED, EXIT_OK

PROJECT = """\
[familiar]
format = "v1"

[project]
name = "Lab"
pipelines = "pipelines.toml"

[[variants.app]]
name = "small"
role = "sensor"

[[commands]]
name = "build"
variant = "app"
run = ["sh", "-c", "mkdir -p out && echo image > out/image.bin && echo built"]
archive_flash = ["out/image.bin"]

[[commands]]
name = "test"
run = ["echo", "tested"]

[[commands]]
name = "fail"
run = ["sh", "-c", "echo broke; exit 3"]
"""

PIPELINES = """\
[familiar]
format = "v1"

[project]
name = "Lab"

[[pipelines]]
name = "check"
steps = [{ run = "build", variant = "small" }, { run = "test" }]

[[pipelines]]
name = "bad"
steps = [{ run = "test" }, { run = "fail" }, { run = "test" }]

[[pipelines]]
name = "outer"
steps = [{ run = "test" }, { pipeline = "check" }]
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


def runs(name):
    """The runs of a pipeline kept in current of Lab, the oldest first."""
    where = store.pipelines_dir(store.default_folder(), "Lab", name)
    return [where / found for found in store.builds(where)]


def record(run):
    return json.loads((run / "run.json").read_text())


def test_a_run_is_kept_with_the_builds_of_its_steps_and_the_logs_of_the_others(capfd, lab):
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes")
    [run] = runs("check")
    assert code == EXIT_OK and run.name.startswith("run.check-")
    assert f"pipeline check: kept in the archive: {run}" in err
    found = record(run)
    assert (found["schema"], found["id"], found["pipeline"], found["result"]) == (1, run.name, "check", "ok")
    assert (found["project"], found["profile"], found["tag"]) == ("Lab", "default", None)
    assert len(found["project_file_sha256"]) == 64 and len(found["pipelines_file_sha256"]) == 64
    build_step, test_step = found["steps"]
    [build] = (run / "builds" / "sensor" / "small").iterdir()
    assert build_step == {"place": "1", "kind": "run", "name": "build", "variant": "small", "board": None,
                          "result": "ok", "seconds": build_step["seconds"], "log": None, "build": build.name}
    assert f"build small: kept with the run of the pipeline: build {build.name}" in err
    assert (build / "build.json").is_file() and (build / "files" / "image.bin").is_file()
    assert "built" in (build / "build.log").read_text()  # its output is in its build.log, not in logs/
    assert (test_step["place"], test_step["log"], test_step["build"]) == ("2", "02-test.log", None)
    assert [p.name for p in (run / "logs").iterdir()] == ["02-test.log"]
    line = (run / "logs" / "02-test.log").read_text()
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d tested\n", line)  # its time
    assert not (store.default_folder() / "Lab" / "current" / "builds").exists()  # not a build of its own
    assert found["size"] > 0 and not [p for p in run.parent.iterdir() if p.name.startswith(".")]
    for path in [run, *run.rglob("*")]:
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600)
    history = json.loads(cli(capfd, "--json", "pipeline", "history")[1])
    assert history[0]["kept"] == run.name
    text = log.path_of("default").read_text()
    assert f"archive: {run.name} kept, ok" in text and str(run) not in text  # the path only with --debug


def test_a_run_that_failed_is_kept_with_the_logs_of_the_steps_that_ran(capfd, lab):
    assert cli(capfd, "pipeline", "run", "bad", "--yes")[0] == EXIT_FAILED
    [run] = runs("bad")
    found = record(run)
    assert found["result"] == "failed"
    assert [(s["place"], s["result"], s["log"]) for s in found["steps"]] == [
        ("1", "ok", "01-test.log"), ("2", "failed", "02-fail.log"), ("3", "not run", None)]
    assert "broke" in (run / "logs" / "02-fail.log").read_text()  # the reason may be in it
    assert sorted(p.name for p in (run / "logs").iterdir()) == ["01-test.log", "02-fail.log"]


def test_a_pipeline_run_by_another_is_kept_in_the_run_of_that_one(capfd, lab):
    assert cli(capfd, "pipeline", "run", "outer", "--yes")[0] == EXIT_OK
    [run] = runs("outer")
    assert runs("check") == []
    steps = record(run)["steps"]
    assert [(s["place"], s["kind"], s["name"]) for s in steps] == [
        ("1", "run", "test"), ("2", "pipeline", "check"), ("2.1", "run", "build"), ("2.2", "run", "test")]
    assert steps[2]["build"] and (run / "builds" / "sensor" / "small" / steps[2]["build"]).is_dir()
    assert sorted(p.name for p in (run / "logs").iterdir()) == ["01-test.log", "02.02-test.log"]
    history = json.loads(cli(capfd, "--json", "pipeline", "history")[1])
    assert {(r["pipeline"], r["kept"]) for r in history} == {("outer", run.name), ("check", None)}


def test_a_folder_of_the_archive_that_cannot_be_used_is_asked_about_once(capfd, lab):
    missing = lab / "no-such-folder"
    user = lab / "config" / "familiar" / "config.toml"
    user.parent.mkdir(parents=True, exist_ok=True)
    user.write_text(f'[familiar]\nformat = "v1"\n\n[archive]\nfolder = "{missing}"\n')
    assert cli(capfd, "config", "trust", "--yes")[0] == EXIT_OK
    code, out, err = cli(capfd, "pipeline", "run", "check")  # no terminal, no --yes: no
    assert code != EXIT_OK and f"familiar: the archive folder {missing} does not exist" in err
    assert "Run pipeline check without keeping it in the archive? needs your answer" in err
    assert "tested" not in out
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes")
    assert code == EXIT_OK and "tested" in out
    assert "kept" not in err and not missing.exists() and runs("check") == []
    assert log.path_of("default").read_text().count("archive: the folder cannot be used") == 2  # once a run
    assert json.loads(cli(capfd, "--json", "pipeline", "history")[1])[0]["kept"] is None
    assert "archive: pipeline check runs without the archive (the user said yes)" in (
        log.path_of("default").read_text())


@pytest.mark.parametrize("place, label, board, name", [
    ("2", "test", None, "02-test.log"), ("2.1", "flash small", "desk", "02.01-flash-small-desk.log"),
    ("12", "script tools/report.py", None, "12-script-tools-report.py.log"),
    ("3", "monitor", "desk", "03-monitor-desk.log"),
])
def test_the_name_of_the_log_of_a_step(place, label, board, name):
    assert act_pipeline_archive.log_name(place, label, board) == name


def test_the_tag_of_a_run_is_in_its_run_json_and_in_every_build_it_keeps(capfd, lab):
    code, out, err = cli(capfd, "pipeline", "run", "outer", "--yes", "--tag", "v0.1.0-rc1")
    [run] = runs("outer")
    assert code == EXIT_OK and f"pipeline outer: kept in the archive (tag v0.1.0-rc1): {run}" in err
    assert record(run)["tag"] == "v0.1.0-rc1"
    [build] = (run / "builds" / "sensor" / "small").iterdir()
    assert json.loads((build / "build.json").read_text())["tag"] == "v0.1.0-rc1"
    assert f"build small: kept with the run of the pipeline (tag v0.1.0-rc1): build {build.name}" in err
    assert f"archive: {run.name} kept, ok (tag v0.1.0-rc1)" in log.path_of("default").read_text()
    assert cli(capfd, "pipeline", "run", "check", "--yes", "--tag", "")[0] == EXIT_OK  # "": none
    assert record(runs("check")[0])["tag"] is None


def test_a_run_whose_tag_matches_archive_keep_is_not_copied_to_the_archive(capfd, lab):
    path = lab / "work" / "familiar.toml"
    path.write_text(PROJECT + '\n[archive]\nkeep = ["v*"]\n')
    assert cli(capfd, "pipeline", "run", "check", "--yes", "--tag", "v0.1.0")[0] == EXIT_OK
    assert not (store.default_folder() / "Lab" / "archive").exists()  # only by hand or with --auto-archive


def test_a_tag_of_a_run_git_would_not_take_is_a_warning_and_a_control_character_is_refused(capfd, lab):
    warning = "WARNING: the tag 'v0.1 final' is not a name git takes for a tag (a space); it is kept as it is"
    code, out, err = cli(capfd, "pipeline", "run", "check", "--tag", "v0.1 final", "--dry-run")
    assert code == EXIT_OK and warning in err and runs("check") == []
    data = json.loads(cli(capfd, "--json", "pipeline", "run", "check", "--tag", "v0.1 final", "--dry-run")[1])
    assert data["tag"] == "v0.1 final"
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes", "--tag", "v0.1 final")
    assert code == EXIT_OK and warning in err and record(runs("check")[0])["tag"] == "v0.1 final"
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes", "--tag", "v1\x1b[2J")
    assert code != EXIT_OK and "a tag cannot hold a control character (U+001B); nothing was done" in err
    assert "\x1b" not in err and "tested" not in out and len(runs("check")) == 1
    code, out, err = cli(capfd, "pipeline", "run", "check", "--tag", "v1\x1b", "--dry-run")
    assert code != EXIT_OK and "control character" in err


def test_of_one_pipeline_only_the_newest_runs_are_kept_with_their_builds(capfd, lab, monkeypatch):
    monkeypatch.setattr(store, "RUN_LIMIT", 2)
    for _ in range(3):
        cli(capfd, "pipeline", "run", "check", "--yes")
    first, second = runs("check")
    err = cli(capfd, "pipeline", "run", "check", "--yes")[2]
    newest = runs("check")
    assert newest[0] == second and len(newest) == 2 and not first.exists()
    assert (f"the oldest runs of pipeline check taken away from current, with their builds (more than 2): "
            f"{first.name}") in err
    assert not [p for p in first.parent.iterdir() if p.name.startswith(".")]  # nothing left half way
    cli(capfd, "pipeline", "run", "bad", "--yes")
    assert len(runs("bad")) == 1 and len(runs("check")) == 2  # the limit is of each pipeline
    assert "archive: 1 oldest run of check taken away" in log.path_of("default").read_text()


def test_a_run_over_the_limit_that_is_in_the_archive_is_said_to_be_there(capfd, lab, monkeypatch):
    monkeypatch.setattr(store, "RUN_LIMIT", 1)
    cli(capfd, "pipeline", "run", "check", "--yes")
    [first] = runs("check")
    copy = store.pipelines_dir(store.default_folder(), "Lab", "check", store.ARCHIVE) / first.name
    copy.mkdir(parents=True)  # as archive add will make it
    err = cli(capfd, "pipeline", "run", "check", "--yes")[2]
    assert f"{first.name} (it is in the archive)" in err and copy.is_dir() and not first.exists()
