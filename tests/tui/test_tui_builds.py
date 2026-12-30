# SPDX-License-Identifier: Apache-2.0
"""The TUI: the builds and the runs of the pipelines kept in the archive, in the panel Builds and in their window,
what one of them holds, its log. Needs [tui]."""

import json

import pytest

pytest.importorskip("textual")

from textual.content import Content  # noqa: E402
from textual.widgets import Checkbox, Input, OptionList, Static, TabbedContent  # noqa: E402

from familiar import actions  # noqa: E402
from familiar.archive import store, transfer  # noqa: E402
from familiar.boards import inventory, ports, usb  # noqa: E402
from familiar.cli.main import main  # noqa: E402
from familiar.config import profiles  # noqa: E402
from familiar.history import board_history  # noqa: E402
from familiar.tui.dialogs.builds import (BuildsScreen, BuildsView, DetailsScreen, LogScreen,  # noqa: E402
                                         RemoveScreen, TagScreen)
from familiar.tui.dialogs.common import OptionsScreen, PipelineOptionsScreen  # noqa: E402
from familiar.tui.panels import BoardsPanel, Panel  # noqa: E402
from familiar.tui.ui import ChooseScreen, ConfirmScreen  # noqa: E402
from familiar.utils import context  # noqa: E402

from tui_helpers import drive, ended, from_menu, to_pipelines, until  # noqa: E402

PROJECT = """\
[familiar]
format = "v1"

[project]
name = "Lab"
pipelines = "pipelines.toml"

[[variants.app]]
name = "small"
role = "nexus"

[[commands]]
name = "build"
variant = "app"
run = ["sh", "-c", "mkdir -p out && echo image > out/image.bin && echo built"]
archive_flash = ["out/image.bin"]

[[commands]]
name = "broken"
variant = "app"
run = ["sh", "-c", "echo broke; exit 3"]
archive_flash = ["out/image.bin"]

[[commands]]
name = "test"
run = ["echo", "tested"]

[[commands]]
name = "install"
variant = "app"
needs = "out/image.bin"
run = ["cat", "{file}"]

[[commands]]
name = "verify"
variant = "app"
needs = "out/image.bin"
run = ["test", "-f", "{file}"]
"""

PIPELINES = """\
[familiar]
format = "v1"

[project]
name = "Lab"

[[pipelines]]
name = "check"
steps = [{ run = "build", variant = "small" }, { run = "test" }]
"""


@pytest.fixture
def kept(home, capfd):
    """In current: a build tagged v1 (also in the archive), a broken one, and a run of check with a build of its own;
    desk has the role nexus. {"build", "broken", "run", "of_run"}: their folders."""
    (home / "work" / "familiar.toml").write_text(PROJECT)
    (home / "work" / "pipelines.toml").write_text(PIPELINES)
    profiles.ensure_default()
    profiles.set_role("default", "desk", "nexus")
    assert main(["config", "trust", "--yes"]) == 0
    assert main(["run", "build", "small", "--yes", "--tag", "v1"]) == 0
    main(["run", "broken", "small", "--yes"])
    assert main(["pipeline", "run", "check", "--yes"]) == 0
    where = store.builds_dir(store.default_folder(), "Lab", "nexus", "small")
    build, broken = (where / name for name in store.builds(where))
    assert main(["archive", "add", build.name]) == 0
    [run] = (store.pipelines_dir(store.default_folder(), "Lab", "check") / name
             for name in store.builds(store.pipelines_dir(store.default_folder(), "Lab", "check")))
    [of_run] = (run / "builds" / "nexus" / "small").iterdir()
    capfd.readouterr()
    return {"build": build, "broken": broken, "run": run, "of_run": of_run}


def rows(app, kind):
    shown = app.screen.query_one(f"#{kind}-list", OptionList)
    return [str(shown.get_option_at_index(i).prompt) for i in range(shown.option_count)]


def tab_labels(app):
    tabs = app.screen.query_one(TabbedContent)
    return [str(tabs.get_tab(kind).label) for kind in ("current-builds", "current-runs", "archive-builds",
                                                        "archive-runs")]


async def open_builds(app, pilot):
    await pilot.press("b")
    await until(pilot, lambda: isinstance(app.screen, BuildsScreen))
    await pilot.pause()


def test_b_shows_the_builds_and_the_runs_of_current_and_of_the_archive(open_ctx, kept):
    build, broken, run, of_run = (kept[key].name for key in ("build", "broken", "run", "of_run"))

    async def scenario(app, pilot):
        await open_builds(app, pilot)
        assert tab_labels(app) == ["Current builds (3)", "Current runs (1)", "Archive builds (1)", "Archive runs (0)"]
        found = rows(app, "current-builds")
        assert found[0].startswith("nexus/small (3, ") and len(found) == 4  # a heading, then the newest first
        assert [line.split()[0] for line in found[1:]] == [of_run, broken, build]
        assert found[1].endswith(f"run {run}") and " v1 " in found[3] and "archived" in found[3]
        assert rows(app, "current-runs")[1].startswith(f"  {run}  ok  2 step(s)  1 build(s)  -  ")  # not marked
        assert rows(app, "archive-runs") == [
            "no runs in the archive (familiar archive add run.ID copies one of current there)"]
        await pilot.press("escape")
        await until(pilot, lambda: not isinstance(app.screen, BuildsScreen))
        await from_menu(app, pilot, "builds")
        await until(pilot, lambda: isinstance(app.screen, BuildsScreen))

    drive(open_ctx(), scenario)


def test_the_search_and_only_failed_are_for_every_tab(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("slash", *"V1")  # any case
        await until(pilot, lambda: tab_labels(app)[0] == "Current builds (1)")
        assert rows(app, "current-runs") == ["nothing found"] and tab_labels(app)[2] == "Archive builds (1)"
        await pilot.press("backspace", "backspace", *"desk")  # a board of the role nexus
        await until(pilot, lambda: tab_labels(app)[0] == "Current builds (3)")
        await pilot.press(*["backspace"] * 4, *"check")  # a pipeline: its run, and the build of its run
        await until(pilot, lambda: tab_labels(app)[:2] == ["Current builds (1)", "Current runs (1)"])
        await pilot.press(*["backspace"] * 5)
        app.screen.query_one("#failed", Checkbox).value = True
        await until(pilot, lambda: tab_labels(app)[:2] == ["Current builds (1)", "Current runs (0)"])
        assert rows(app, "current-builds")[1].split()[0] == kept["broken"].name

    drive(open_ctx(), scenario)


def test_enter_shows_what_a_build_holds_and_its_log(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("enter")  # the newest: the build of the run
        await until(pilot, lambda: isinstance(app.screen, DetailsScreen))
        lines = app.screen.lines
        assert "command: build" in lines and "variant: small" in lines and "result: ok (exit code 0)" in lines
        assert f"run: {kept['run'].name}" in lines and "files/image.bin: 0.0 MiB" in lines
        await pilot.press("enter")  # Show the log
        await until(pilot, lambda: isinstance(app.screen, LogScreen))
        assert any(line.endswith(" built") for line in app.screen.lines)
        assert app.screen.end[0].endswith(" lines") and not app.screen.end[0].startswith("the last")
        await pilot.press("escape", "escape")
        await until(pilot, lambda: isinstance(app.screen, BuildsScreen))

    drive(open_ctx(), scenario)


def test_enter_on_a_run_shows_its_steps_and_the_log_of_each(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "current-runs")
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, DetailsScreen))
        lines = app.screen.lines
        assert "pipeline: check" in lines and "result: ok" in lines
        assert any(line.startswith("1: build small: ok") for line in lines) and f"build {kept['of_run'].name}" in lines
        assert any(line.startswith("2: test: ok") for line in lines) and "log logs/02-test.log" in lines
        await pilot.press("enter")  # Show a log
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == ["1. build.log", "2. 02-test.log"]
        await pilot.press("down", "enter")
        await until(pilot, lambda: isinstance(app.screen, LogScreen))
        assert any(line.endswith(" tested") for line in app.screen.lines)

    drive(open_ctx(), scenario)


def test_a_build_removed_from_its_run_is_said_to_be_removed(open_ctx, kept):
    assert main(["archive", "remove", kept["of_run"].name, "--yes"]) == 0

    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "current-runs")
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, DetailsScreen))
        assert f"build {kept['of_run'].name} (removed)" in app.screen.lines
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == ["2. 02-test.log"]

    drive(open_ctx(), scenario)


def test_b_without_a_project_says_so(open_ctx, home):
    async def scenario(app, pilot):
        await pilot.press("b")
        await until(pilot, lambda: app.notified)
        assert not isinstance(app.screen, BuildsScreen)

    drive(open_ctx(), scenario)


def title(panel):
    """The title of a panel as text, without its markup."""
    return Content.from_markup(panel.border_title).plain


def ids(app, tab):
    return [cells[0] for cells in app.query_one(f"#builds-{tab}", Panel).rows()]


def test_the_panel_builds_shows_the_builds_of_current_in_its_tabs_and_b_goes_to_the_next(open_ctx, kept):
    build, broken, run, of_run = (kept[key].name for key in ("build", "broken", "run", "of_run"))

    async def scenario(app, pilot):
        await until(pilot, lambda: ids(app, "all"))
        every = app.query_one("#builds-all", Panel)
        assert every.headings() == ["── nexus/small (3) ──"] and title(every) == "All | Single | Pipelines"
        assert ids(app, "all") == [of_run, broken, build]  # the newest first
        [first, second, third] = every.rows()
        assert first[1:] == ["build", "ok", "-", "0.0 MiB", run, "-"] and second[1:4] == ["broken", "failed", "-"]
        assert third[1:] == ["build", "ok", "v1", "0.0 MiB", "-", "yes"]  # Run, Archived
        assert app.query_one("#builds-single", Panel).rows()[1][5:] == ["yes"]  # no Run
        assert ids(app, "single") == [broken, build] and ids(app, "pipelines") == [of_run]
        assert app.query_one("#builds-pipelines", Panel).rows()[0][5:] == [run, "-"]
        assert [app.query_one(f"#builds-{t}").display for t in ("all", "single", "pipelines")] == [True, False, False]
        await pilot.press("B")
        await pilot.pause()
        assert [app.query_one(f"#builds-{t}").display for t in ("all", "single", "pipelines")] == [False, True, False]
        assert app.builds_side == "single"
        await pilot.press("B", "B")
        await pilot.pause()
        assert app.query_one("#builds-all").display and app.builds_side == "all"

    drive(open_ctx(), scenario)


def test_enter_on_a_build_of_the_panel_shows_what_it_holds(open_ctx, kept):
    async def scenario(app, pilot):
        await until(pilot, lambda: ids(app, "all"))
        app.query_one("#builds-all", Panel).query_one("DataTable").focus()
        await pilot.press("enter")  # the newest: the build of the run
        await until(pilot, lambda: isinstance(app.screen, DetailsScreen))
        assert f"run: {kept['run'].name}" in app.screen.lines

    drive(open_ctx(), scenario)


def test_single_and_pipelines_show_the_builds_of_the_highlighted_board_not_of_its_role(open_ctx, kept, monkeypatch):
    build, broken, of_run = (kept[key].name for key in ("build", "broken", "of_run"))
    monkeypatch.setattr(usb, "scan", lambda: [])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", "AA:BB:CC:00:00:01"),
                    "shelf": inventory.Board("shelf", "esp32c6-usb", "AA:BB:CC:00:00:02"),
                    "spare": inventory.Board("spare", "esp32c6-usb", "AA:BB:CC:00:00:03")})
    profiles.set_role("default", "spare", "nexus")  # the role of desk too: it does not choose the builds
    board_history.add("run", "desk", command="broken", variant="small", kept=broken)  # kept by a run on desk
    board_history.add("run", "desk", command="build", variant="small", build=build)  # flashed on desk
    board_history.add("run", "shelf", command="build", variant="small", pipeline="check", kept=of_run)

    async def scenario(app, pilot):
        boards = app.query_one(BoardsPanel)
        every, single, runs = (app.query_one(f"#builds-{tab}", Panel) for tab in ("all", "single", "pipelines"))
        await until(pilot, lambda: boards.read)
        boards.choose("desk")
        await until(pilot, lambda: title(single).endswith(" ── desk"))
        assert ids(app, "single") == [broken, build] and not ids(app, "pipelines")
        assert runs.note == ("no builds of desk (kept by a run on it, kept for it, or flashed on it) of runs of "
                             "pipelines in current")
        assert len(ids(app, "all")) == 3 and title(every) == "All | Single | Pipelines"  # All: every build
        boards.choose("shelf")
        await until(pilot, lambda: ids(app, "pipelines") == [of_run])
        assert not ids(app, "single") and title(runs).endswith(" ── shelf")
        boards.choose("spare")
        await until(pilot, lambda: title(single).endswith(" ── spare"))
        assert not ids(app, "single") and not ids(app, "pipelines") and len(ids(app, "all")) == 3

    drive(open_ctx(), scenario)


def test_r_on_a_command_that_keeps_its_build_keeps_it_for_the_highlighted_board(open_ctx, kept, monkeypatch):
    monkeypatch.setattr(usb, "scan", lambda: [])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", "AA:BB:CC:00:00:01")})

    async def scenario(app, pilot):
        boards, single = app.query_one(BoardsPanel), app.query_one("#builds-single", Panel)
        await until(pilot, lambda: boards.read)
        boards.choose("desk")
        app.query_one("#commands", Panel).choose("build")
        await until(pilot, lambda: title(single).endswith(" ── desk")
                    and app.query_one("#variants", Panel).current() == "small")
        assert not ids(app, "single")
        await pilot.press("r")
        await until(pilot, lambda: len(ids(app, "single")) == 1)
        [event] = [e for e in board_history.read()[0] if e["event"] == "built"]
        assert (event["board"], event["command"], event["variant"], event["result"]) == ("desk", "build", "small", "ok")
        assert ids(app, "single") == [event["kept"]] and len(ids(app, "all")) == 4

    drive(open_ctx(), scenario)


def archived(kept, key):
    """Where the archive keeps the build kept[key]."""
    return store.builds_dir(store.default_folder(), "Lab", "nexus", "small", store.ARCHIVE) / kept[key].name


async def on_panel(app, pilot, *keys):
    """The focus on the tab All of the panel Builds (the newest build highlighted: the one of the run), then keys."""
    await until(pilot, lambda: ids(app, "all"))
    app.query_one("#builds-all", Panel).query_one("DataTable").focus()
    await pilot.press(*keys)


def test_a_in_the_panel_copies_the_highlighted_build_and_not_a_build_of_a_run(open_ctx, kept):
    async def scenario(app, pilot):
        await on_panel(app, pilot, "a")
        await until(pilot, lambda: any("is a build of the run" in text for text in app.notified))
        await pilot.press("down", "a")  # broken
        await until(pilot, lambda: "copied 1 build(s) to the archive, 0.0 MiB" in app.notified)
        assert archived(kept, "broken").is_dir()
        assert app.query_one("#builds-all", Panel).rows()[1][6] == "yes"

    drive(open_ctx(), scenario)


def test_space_marks_builds_and_delete_removes_them_after_a_yes(open_ctx, kept):
    build, broken = kept["build"].name, kept["broken"].name

    async def scenario(app, pilot):
        await on_panel(app, pilot, "down", "space", "down", "space")
        await until(pilot, lambda: ids(app, "all")[1:] == [f"● {broken}", f"● {build}"])
        assert ids(app, "single") == [f"● {broken}", f"● {build}"]  # the same marks in every tab
        await pilot.press("delete")
        await until(pilot, lambda: isinstance(app.screen, RemoveScreen))
        assert app.screen.question == "Remove these 2 build(s) from current (0.0 MiB)? This cannot be undone."
        assert any(line.startswith(f"WARNING: {broken} is not in the archive: it goes for good")
                   for line in app.screen.details) and app.screen.query("#copy")
        await pilot.press("y")
        await until(pilot, lambda: "removed 2 build(s) from current, 0.0 MiB" in app.notified)
        assert not kept["build"].exists() and not kept["broken"].exists() and archived(kept, "build").is_dir()
        await until(pilot, lambda: ids(app, "all") == [kept["of_run"].name])

    drive(open_ctx(), scenario)


def test_cancel_has_the_focus_and_removes_nothing(open_ctx, kept):
    async def scenario(app, pilot):
        await on_panel(app, pilot, "delete")
        await until(pilot, lambda: isinstance(app.screen, RemoveScreen))
        await pilot.press("enter")  # Cancel
        await until(pilot, lambda: not isinstance(app.screen, RemoveScreen))
        await pilot.pause()
        assert kept["of_run"].is_dir() and not any(text.startswith("removed") for text in app.notified)

    drive(open_ctx(), scenario)


def test_copy_to_the_archive_first_copies_the_whole_run_then_removes_its_build(open_ctx, kept):
    async def scenario(app, pilot):
        await on_panel(app, pilot, "delete")  # the build of the run
        await until(pilot, lambda: isinstance(app.screen, RemoveScreen))
        app.screen.query_one("#copy").press()
        await until(pilot, lambda: any(text.startswith("copied to the archive, then removed 1 build(s)")
                                       for text in app.notified))
        run = store.pipelines_dir(store.default_folder(), "Lab", "check", store.ARCHIVE) / kept["run"].name
        assert (run / "builds" / "nexus" / "small" / kept["of_run"].name).is_dir() and not kept["of_run"].exists()

    drive(open_ctx(), scenario)


def test_when_the_copy_first_fails_nothing_is_removed(open_ctx, kept, monkeypatch):
    def fails(*args):
        raise store.ArchiveError("no space left")

    monkeypatch.setattr(transfer, "copy", fails)

    async def scenario(app, pilot):
        await on_panel(app, pilot, "down", "delete")  # broken
        await until(pilot, lambda: isinstance(app.screen, RemoveScreen))
        app.screen.query_one("#copy").press()
        await until(pilot, lambda: any("nothing was removed" in text for text in app.notified))
        assert kept["broken"].is_dir() and not archived(kept, "broken").exists()

    drive(open_ctx(), scenario)


def test_the_window_removes_the_last_copy_from_the_archive_with_a_warning(open_ctx, kept):
    assert main(["archive", "remove", kept["build"].name, "--yes"]) == 0  # the copy in the archive is the last one

    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("right", "right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "archive-builds")
        await pilot.press("a")
        await until(pilot, lambda: "in the archive already: a copies from current to the archive" in app.notified)
        await pilot.press("delete")
        await until(pilot, lambda: isinstance(app.screen, RemoveScreen))
        assert not app.screen.query("#copy")
        assert f"WARNING: {kept['build'].name} is the last copy (it is not in current): it goes for good" in \
            app.screen.details
        await pilot.press("y")
        await until(pilot, lambda: "removed 1 build(s) from the archive, 0.0 MiB" in app.notified)
        await until(pilot, lambda: tab_labels(app)[2] == "Archive builds (0)")
        assert not archived(kept, "build").exists() and isinstance(app.screen, BuildsScreen)

    drive(open_ctx(), scenario)


def space(app):
    return str(app.screen.query_one("#space", Static).content)


def test_space_in_the_window_marks_a_run_and_a_copies_it(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        assert space(app).startswith("current: ") and " MiB, 3 build(s), 1 run(s) · archive: " in space(app)
        assert " MiB, 1 build(s), 0 run(s) · free: " in space(app) and space(app).endswith(" GiB")
        await pilot.press("right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "current-runs")
        await pilot.press("space")
        await until(pilot, lambda: rows(app, "current-runs")[1].startswith(f"● {kept['run'].name}"))
        await pilot.press("a")
        await until(pilot, lambda: any(text.startswith("copied 1 run(s) to the archive") for text in app.notified))
        await until(pilot, lambda: tab_labels(app)[3] == "Archive runs (1)")
        assert rows(app, "current-runs")[1].startswith(f"  {kept['run'].name}")  # the marks go
        assert " MiB, 2 build(s), 1 run(s) · free: " in space(app)  # read again: the run with its build

    drive(open_ctx(), scenario)


def test_t_tags_the_highlighted_build_and_an_empty_tag_takes_it_away(open_ctx, kept):
    of_run, build = kept["of_run"].name, kept["build"].name

    async def scenario(app, pilot):
        await on_panel(app, pilot, "t")  # the build of the run
        await until(pilot, lambda: isinstance(app.screen, TagScreen))
        assert app.screen.query_one(Input).value == ""
        await pilot.press(*"v2", "enter")
        await until(pilot, lambda: f"tagged {of_run} v2 (was none) in current" in app.notified)
        await until(pilot, lambda: app.query_one("#builds-all", Panel).rows()[0][3] == "v2")
        await pilot.press("down", "down", "t")  # build: v1, in current and in the archive
        await until(pilot, lambda: isinstance(app.screen, TagScreen))
        assert app.screen.query_one(Input).value == "v1"
        app.screen.query_one(Input).value = ""
        await pilot.press("enter")
        await until(pilot, lambda: f"took the tag away from {build} (was v1) in current and the archive"
                    in app.notified)
        assert json.loads((archived(kept, "build") / "build.json").read_text())["tag"] is None

    drive(open_ctx(), scenario)


def test_a_tag_with_a_control_character_is_refused_and_changes_nothing(open_ctx, kept):
    async def scenario(app, pilot):
        await on_panel(app, pilot, "t")
        await until(pilot, lambda: isinstance(app.screen, TagScreen))
        app.screen.query_one(Input).value = "v\x072"
        await pilot.press("enter")
        await until(pilot, lambda: any("a tag cannot hold a control character" in text for text in app.notified))
        assert json.loads((kept["of_run"] / "build.json").read_text())["tag"] is None

    drive(open_ctx(), scenario)


def test_t_and_f_on_a_run_say_what_they_are_for_and_work_on_the_highlighted_build_only(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "current-runs")
        await pilot.press("t")
        await until(pilot, lambda: any("is a run of a pipeline: archive tag is for a build" in text
                                       for text in app.notified))
        await pilot.press("f")
        await until(pilot, lambda: "f flashes a build: choose one of the builds of the run" in app.notified)
        await pilot.press("left")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "current-builds")
        await pilot.press("space", "t")
        await until(pilot, lambda: isinstance(app.screen, TagScreen))
        assert "t tags the highlighted build, not the marked ones" in app.notified

    drive(open_ctx(), scenario)


def test_f_flashes_the_highlighted_build_with_the_command_chosen(open_ctx, kept):
    async def scenario(app, pilot):
        await on_panel(app, pilot, "f")  # the build of the run
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == ["install", "verify"]  # the commands with needs and {file}
        await pilot.press("enter")
        tab = await ended(pilot, app)
        assert tab.state == "ok" and tab.lines()[0] == "image"  # the copy kept, as {file}
        assert f"build {kept['of_run'].name}" in tab.title_text

    drive(open_ctx(), scenario)


def test_f_in_the_window_flashes_a_build_of_the_archive_and_closes_the_window(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        await pilot.press("right", "right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "archive-builds")
        await pilot.press("f")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("down", "enter")  # verify
        tab = await ended(pilot, app)
        assert tab.state == "ok" and not isinstance(app.screen, BuildsScreen)
        assert f"build {kept['build'].name}" in tab.title_text

    drive(open_ctx(), scenario)


def test_f_says_when_no_command_can_flash_the_build(open_ctx, kept):
    record = json.loads((kept["broken"] / "build.json").read_text())
    (kept["broken"] / "build.json").write_text(json.dumps(dict(record, flash=[])))  # no copy of image.bin

    async def scenario(app, pilot):
        await on_panel(app, pilot, "down", "f")  # broken
        await until(pilot, lambda: any(text.startswith(f"no command can flash build {kept['broken'].name}")
                                       for text in app.notified))
        assert not isinstance(app.screen, ChooseScreen)

    drive(open_ctx(), scenario)


def tagged(where, tag):
    """The builds of a folder of builds with this tag."""
    return [name for name in store.builds(where) if json.loads((where / name / "build.json").read_text())["tag"] == tag]


def test_big_r_on_a_pipeline_tags_the_run_and_its_builds_and_copies_it_to_the_archive(open_ctx, kept):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "check")
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, PipelineOptionsScreen))
        app.screen.query_one("#tag", Input).value = "rc1"
        app.screen.query_one("#auto_archive", Checkbox).value = True
        app.screen.query_one("#run").press()
        tab = await ended(pilot, app)
        assert tab.state == "ok" and tab.title_text == "pipeline check · tag rc1 · auto-archive"

    drive(open_ctx(), scenario)
    where = store.pipelines_dir(store.default_folder(), "Lab", "check", store.ARCHIVE)
    [run] = (where / name for name in store.builds(where))  # only the new run is in the archive
    assert json.loads((run / "run.json").read_text())["tag"] == "rc1"
    assert len(tagged(run / "builds" / "nexus" / "small", "rc1")) == 1


def test_big_r_dry_run_of_a_pipeline_says_the_warnings_of_its_tag_and_runs_nothing(open_ctx, kept):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "check")
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, PipelineOptionsScreen))
        app.screen.query_one("#tag", Input).value = "a..b"
        app.screen.query_one("#dry").press()
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: pipeline check · tag a..b"
        assert any("is not a name git takes for a tag (..)" in text for text in app.notified)

    drive(open_ctx(), scenario)
    where = store.pipelines_dir(store.default_folder(), "Lab", "check")
    assert len(store.builds(where)) == 1  # the run of the fixture only


async def build_options(app, pilot, command):
    """R on a command of the panel, once its variant is highlighted."""
    app.query_one("#commands", Panel).choose(command)
    await until(pilot, lambda: app.query_one("#variants", Panel).current() == "small")
    await pilot.press("R")
    await until(pilot, lambda: isinstance(app.screen, OptionsScreen))


def test_big_r_on_a_command_that_keeps_its_build_tags_it(open_ctx, kept):
    async def scenario(app, pilot):
        await build_options(app, pilot, "build")
        app.screen.query_one("#tag", Input).value = "v9"
        app.screen.query_one("#run").press()
        tab = await ended(pilot, app)
        assert tab.state == "ok" and tab.title_text.endswith(" · tag v9")

    drive(open_ctx(), scenario)
    assert len(tagged(store.builds_dir(store.default_folder(), "Lab", "nexus", "small"), "v9")) == 1


def test_big_r_on_a_command_that_keeps_no_build_has_no_tag(open_ctx, kept):
    async def scenario(app, pilot):
        app.query_one("#commands", Panel).choose("test")
        await pilot.pause()
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, OptionsScreen))
        assert not app.screen.query("#tag")

    drive(open_ctx(), scenario)


def test_big_r_with_a_control_character_in_the_tag_runs_nothing(open_ctx, kept):
    where = store.builds_dir(store.default_folder(), "Lab", "nexus", "small")
    before = store.builds(where)

    async def scenario(app, pilot):
        await build_options(app, pilot, "build")
        app.screen.query_one("#tag", Input).value = "v\x079"
        app.screen.query_one("#run").press()
        await until(pilot, lambda: any("a tag cannot hold a control character" in text for text in app.notified))

    drive(open_ctx(), scenario)
    assert store.builds(where) == before


def test_the_box_of_the_window_keeps_builds_in_a_tab_and_b_goes_there_again(open_ctx, kept):
    async def scenario(app, pilot):
        await open_builds(app, pilot)
        app.screen.query_one("#in-tab", Checkbox).value = True
        await until(pilot, lambda: app.views_in_tab == ("builds",))
        assert 'views_in_tab = ["builds"]' in context.user_file().read_text()
        await pilot.press("escape")
        await until(pilot, lambda: not isinstance(app.screen, BuildsScreen))
        await pilot.press("b")
        await until(pilot, lambda: isinstance(app.tab.view, BuildsView))
        view = app.tab.view
        assert app.tab.name == "builds of Lab" and len(app.screen_stack) == 1 and view.query_one("#in-tab").value
        await pilot.press("right")  # its keys work in the tab
        await until(pilot, lambda: view.query_one(TabbedContent).active == "current-runs")
        await pilot.press("0")
        await until(pilot, lambda: app.tab is app.tabs[0])
        await pilot.press("b")  # the same tab, not one more
        await until(pilot, lambda: isinstance(app.tab.view, BuildsView))
        assert len(app.tabs) == 2
        await pilot.press("x")
        await until(pilot, lambda: len(app.tabs) == 1 and app.tab is app.tabs[0])

    drive(open_ctx(), scenario)


def test_a_copy_in_the_tab_of_builds_reads_it_again_and_q_asks_first(open_ctx, kept):
    actions.act_config.set_view_in_tab(open_ctx(), "builds", True, ())

    async def scenario(app, pilot):
        await pilot.press("b")
        await until(pilot, lambda: isinstance(app.tab.view, BuildsView))
        view = app.tab.view
        await pilot.pause()
        await pilot.press("down", "a")  # broken
        await until(pilot, lambda: "copied 1 build(s) to the archive, 0.0 MiB" in app.notified)
        await until(pilot, lambda: str(view.query_one(TabbedContent).get_tab("archive-builds").label)
                    == "Archive builds (2)")
        await pilot.press("q")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "1 view(s) open in a tab (builds of Lab). Quit?"

    drive(open_ctx(), scenario)
