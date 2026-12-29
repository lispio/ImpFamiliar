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

[[commands]]
name = "install"
variant = "app"
needs = "out/image.bin"
run = ["sh", "-c", "cat \\"$0\\" > installed.txt", "{file}"]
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


def build_of(run):
    """The one build a run of check keeps."""
    [build] = (run / "builds" / "sensor" / "small").iterdir()
    return build


def plain():
    """The builds of current of Lab that are not of a run, the oldest first."""
    where = store.builds_dir(store.default_folder(), "Lab", "sensor", "small")
    return [where / found for found in store.builds(where)]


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


def test_archive_list_shows_the_builds_of_runs_and_with_runs_the_runs(capfd, lab):
    assert cli(capfd, "pipeline", "run", "check", "--yes", "--tag", "rc1")[0] == EXIT_OK
    assert cli(capfd, "run", "build", "small", "--yes")[0] == EXIT_OK
    [run], [own] = runs("check"), plain()
    build = build_of(run)
    rows = json.loads(cli(capfd, "--json", "archive", "list")[1])
    assert [(r["id"], r["run"]) for r in rows] == [(own.name, None), (build.name, run.name)]  # the newest first
    out = cli(capfd, "archive", "list")[1]
    assert re.search(rf"  {build.name} .* rc1 .* -  run {run.name}\n?$", out, re.M)
    code, out, err = cli(capfd, "archive", "list", "--runs")
    assert code == EXIT_OK and out.startswith("check (1, ")
    assert re.search(rf"  {run.name}  ok  2 step\(s\)  1 build\(s\)  rc1  .*  -$", out, re.M)
    [row] = json.loads(cli(capfd, "--json", "archive", "list", "--runs")[1])
    assert (row["pipeline"], row["id"], row["steps"], row["builds"], row["removed"], row["tag"]) == (
        "check", run.name, 2, 1, 0, "rc1")
    assert (row["in_current"], row["in_archive"], row["path"]) == (True, False, str(run))
    assert cli(capfd, "archive", "list", "--runs", "--tag", "other")[1] == "no runs tagged other in current\n"
    assert cli(capfd, "archive", "list", "--runs", "--archived")[1] == (
        "no runs in the archive (familiar archive add run.ID copies one of current there)\n")


def test_a_run_goes_to_the_archive_whole_and_a_build_of_it_only_with_it(capfd, lab):
    assert cli(capfd, "pipeline", "run", "check", "--yes")[0] == EXIT_OK
    [run] = runs("check")
    build = build_of(run)
    code, out, err = cli(capfd, "archive", "add", build.name)
    assert code != EXIT_OK and (f"{build.name} is a build of the run {run.name}: it goes to the archive with it: "
                                f"familiar archive add {run.name}") in err
    code, out, err = cli(capfd, "archive", "add", run.name, "--dry-run")
    assert code == EXIT_OK and f"  {run.name}  pipeline check  ok  " in out
    assert "would copy 1 run(s) to the archive" in out
    code, out, err = cli(capfd, "archive", "add", run.name)
    copy = store.pipelines_dir(store.default_folder(), "Lab", "check", store.ARCHIVE) / run.name
    assert code == EXIT_OK and "copied 1 run(s) to the archive" in out and run.is_dir()
    assert record(copy) == record(run) and (copy / "logs" / "02-test.log").is_file()
    assert (copy / "builds" / "sensor" / "small" / build.name / "files" / "image.bin").is_file()
    assert f"{run.name}: in the archive already, nothing to copy" in cli(capfd, "archive", "add", run.name)[2]
    assert json.loads(cli(capfd, "--json", "archive", "list", "--runs")[1])[0]["in_archive"] is True
    [row] = json.loads(cli(capfd, "--json", "archive", "list", "--runs", "--archived")[1])
    assert (row["id"], row["in_current"]) == (run.name, True)
    code, out, err = cli(capfd, "archive", "add", "run.check-2000-01-01T00-00-00")
    assert code != EXIT_OK and ("no run run.check-2000-01-01T00-00-00 in current; see: familiar archive list "
                                "--runs") in err


def test_archive_add_tag_copies_the_runs_and_the_builds_of_their_own_of_that_tag(capfd, lab):
    assert cli(capfd, "pipeline", "run", "check", "--yes", "--tag", "rc1")[0] == EXIT_OK
    assert cli(capfd, "run", "build", "small", "--yes", "--tag", "rc1")[0] == EXIT_OK
    [run], [own] = runs("check"), plain()
    assert own.name != build_of(run).name  # the same second: an ID of its own all the same
    code, out, err = cli(capfd, "archive", "add", "--tag", "rc1", "--dry-run")
    assert code == EXIT_OK and "would copy 1 build(s) and 1 run(s) to the archive" in out
    rows = json.loads(cli(capfd, "--json", "archive", "add", "--tag", "rc1")[1])
    assert [(r["id"], r["kind"]) for r in rows] == [(own.name, "build"), (run.name, "run")]  # not the build of run


def test_a_run_is_removed_with_its_builds_and_a_build_of_it_alone_is_a_warning(capfd, lab):
    assert cli(capfd, "pipeline", "run", "check", "--yes")[0] == EXIT_OK
    [run] = runs("check")
    build = build_of(run)
    code, out, err = cli(capfd, "archive", "remove", build.name, "--dry-run")
    assert code == EXIT_OK and (f"WARNING: {build.name} is a build of the run {run.name}: the run keeps its result "
                                "and logs, the build is shown as removed") in err
    assert f"keep it first with familiar archive add {run.name}" in err
    assert f"run {run.name}" in out and "would remove 1 build(s) from current" in out
    assert cli(capfd, "archive", "remove", build.name, "--yes")[0] == EXIT_OK
    assert not build.exists() and run.is_dir()
    [row] = json.loads(cli(capfd, "--json", "archive", "list", "--runs")[1])
    assert (row["builds"], row["removed"]) == (0, 1)
    assert "  0 build(s), 1 removed  " in cli(capfd, "archive", "list", "--runs")[1]
    code, out, err = cli(capfd, "archive", "remove", run.name, "--yes")
    assert code == EXIT_OK and "removed 1 run(s) from current" in out and not run.exists()
    assert cli(capfd, "archive", "list", "--runs")[1] == (
        "no runs in current (familiar pipeline run keeps every run)\n")
    code, out, err = cli(capfd, "archive", "remove", run.name, "--yes")
    assert code != EXIT_OK and f"no run {run.name} in current; see: familiar archive list --runs" in err


def test_a_build_of_a_run_is_found_by_flash_and_tag_and_a_run_cannot_be_tagged(capfd, lab):
    (lab / "work" / "familiar.toml").write_text(PROJECT + '\n[archive]\nkeep = ["v*"]\n')
    assert cli(capfd, "pipeline", "run", "check", "--yes")[0] == EXIT_OK
    [run] = runs("check")
    build = build_of(run)
    code, out, err = cli(capfd, "archive", "flash", "latest", "install", "--dry-run")
    assert code == EXIT_OK and out.startswith(f"build {build.name}: {build / 'files' / 'image.bin'}\n")
    assert cli(capfd, "archive", "tag", build.name, "v1")[0] == EXIT_OK
    assert json.loads((build / "build.json").read_text())["tag"] == "v1"
    assert not (store.default_folder() / "Lab" / "archive").exists()  # keep is not for the builds of a run
    code, out, err = cli(capfd, "archive", "tag", run.name, "v1")
    assert code != EXIT_OK and ("archive tag is for a build; a run gets its tag when it runs: familiar pipeline "
                                "run NAME --tag TAG") in err
    assert record(run)["tag"] is None


def test_archive_info_says_the_runs_of_each_pipeline(capfd, lab):
    assert cli(capfd, "pipeline", "run", "check", "--yes")[0] == EXIT_OK
    data = json.loads(cli(capfd, "--json", "archive", "info")[1])
    [row] = data["runs"]["current"]
    assert data["runs"]["limit"] == store.RUN_LIMIT and data["runs"]["archive"] == []
    assert (row["pipeline"], row["runs"]) == ("check", 1) and row["size"] > 0
    assert data["current"]["builds"] == []  # a build of a run is not a build of its own
    out = cli(capfd, "archive", "info")[1]
    assert (f"runs of pipelines in current: 1 (the last {store.RUN_LIMIT} of each pipeline, with their builds; the "
            "oldest go)\n  check  1  ") in out
    assert "runs of pipelines in the archive: 0" in out


def test_auto_archive_copies_the_run_to_the_archive_whatever_its_result(capfd, lab):
    data = json.loads(cli(capfd, "--json", "pipeline", "run", "check", "--auto-archive", "--dry-run")[1])
    assert data["auto_archive"] is True and runs("check") == []
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes", "--auto-archive", "--tag", "rc1")
    [run] = runs("check")
    copy = store.pipelines_dir(store.default_folder(), "Lab", "check", store.ARCHIVE) / run.name
    assert code == EXIT_OK and f"pipeline check: copied to the archive (--auto-archive): {copy}" in err
    assert record(copy) == record(run) and record(copy)["tag"] == "rc1" and run.is_dir()  # current keeps its own
    assert (copy / "builds" / "sensor" / "small" / build_of(run).name / "files" / "image.bin").is_file()
    assert f"archive: {run.name} added (--auto-archive)" in log.path_of("default").read_text()
    assert cli(capfd, "pipeline", "run", "bad", "--yes", "--auto-archive")[0] == EXIT_FAILED
    [failed] = runs("bad")
    kept_for_good = store.pipelines_dir(store.default_folder(), "Lab", "bad", store.ARCHIVE) / failed.name
    assert record(kept_for_good)["result"] == "failed" and (kept_for_good / "logs" / "02-fail.log").is_file()
    assert cli(capfd, "pipeline", "run", "check", "--yes")[0] == EXIT_OK  # without it: only in current
    assert len(runs("check")) == 2 and len(list(copy.parent.iterdir())) == 1


def test_a_run_auto_archive_cannot_copy_is_a_warning_and_the_pipeline_ends_as_it_did(capfd, lab):
    blocked = store.pipelines_dir(store.default_folder(), "Lab", "check", store.ARCHIVE)
    blocked.parent.mkdir(parents=True)
    blocked.write_text("not a folder\n")
    code, out, err = cli(capfd, "pipeline", "run", "check", "--yes", "--auto-archive")
    [run] = runs("check")
    assert code == EXIT_OK and f"WARNING: pipeline check: {run.name} was not copied to the archive (" in err
    assert f"it is in current: familiar archive add {run.name}" in err and record(run)["result"] == "ok"
    assert f"archive: {run.name} not added (--auto-archive)" in log.path_of("default").read_text()
