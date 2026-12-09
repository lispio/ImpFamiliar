# SPDX-License-Identifier: Apache-2.0
"""The actions (the core) with a FakeUi: what they ask, and what a yes or a no does, without a terminal."""

import os

import pytest

from familiar import actions, log, trust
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
