# SPDX-License-Identifier: Apache-2.0
"""The TUI: the builds and the runs of the pipelines kept in the archive, in the panel Builds and in their window,
what one of them holds, its log. Needs [tui]."""

import pytest

pytest.importorskip("textual")

from textual.widgets import Checkbox, OptionList, TabbedContent  # noqa: E402

from familiar.archive import store  # noqa: E402
from familiar.boards import inventory, ports, usb  # noqa: E402
from familiar.cli.main import main  # noqa: E402
from familiar.config import profiles  # noqa: E402
from familiar.tui.dialogs.builds import BuildsScreen, DetailsScreen, LogScreen  # noqa: E402
from familiar.tui.panels import BoardsPanel, Panel  # noqa: E402
from familiar.tui.ui import ChooseScreen  # noqa: E402

from tui_helpers import drive, from_menu, until  # noqa: E402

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
        assert rows(app, "current-runs")[1].startswith(f"{run}  ok  2 step(s)  1 build(s)  -  ")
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


def ids(app, tab):
    return [cells[0] for cells in app.query_one(f"#builds-{tab}", Panel).rows()]


def test_the_panel_builds_shows_the_builds_of_current_in_its_tabs_and_b_goes_to_the_next(open_ctx, kept):
    build, broken, run, of_run = (kept[key].name for key in ("build", "broken", "run", "of_run"))

    async def scenario(app, pilot):
        await until(pilot, lambda: ids(app, "all"))
        every = app.query_one("#builds-all", Panel)
        assert every.headings() == ["── nexus/small (3) ──"] and str(every.border_title).endswith("Pipelines[/]")
        assert ids(app, "all") == [of_run, broken, build]  # the newest first
        [first, second, third] = every.rows()
        assert first[1:] == ["build", "ok", "-", "0.0 MiB", run] and second[1:4] == ["broken", "failed", "-"]
        assert third[1:] == ["build", "ok", "v1", "0.0 MiB", "archived"]
        assert ids(app, "single") == [broken, build] and ids(app, "pipelines") == [of_run]
        assert app.query_one("#builds-pipelines", Panel).rows()[0][5:] == [run, "-"]
        assert [app.query_one(f"#builds-{t}").display for t in ("all", "single", "pipelines")] == [True, False, False]
        await pilot.press("B")
        await pilot.pause()
        assert [app.query_one(f"#builds-{t}").display for t in ("all", "single", "pipelines")] == [False, True, False]
        assert "bold reverse @click=app.show_builds('single')" in str(every.border_title)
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


def test_the_panel_builds_shows_the_builds_of_the_role_of_the_highlighted_board(open_ctx, kept, monkeypatch):
    monkeypatch.setattr(usb, "scan", lambda: [])
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", "AA:BB:CC:00:00:01"),
                    "shelf": inventory.Board("shelf", "esp32c6-usb", "AA:BB:CC:00:00:02"),
                    "spare": inventory.Board("spare", "esp32c6-usb", "AA:BB:CC:00:00:03")})
    profiles.set_role("default", "shelf", "node")

    async def scenario(app, pilot):
        boards = app.query_one(BoardsPanel)
        every, single, runs = (app.query_one(f"#builds-{tab}", Panel) for tab in ("all", "single", "pipelines"))
        await until(pilot, lambda: ids(app, "single"))
        boards.choose("shelf")
        await until(pilot, lambda: not ids(app, "single"))
        assert single.note == "no builds of the role node in current outside the pipelines"
        assert not ids(app, "pipelines")
        assert str(single.border_title).endswith(" ── node") and str(runs.border_title).endswith(" ── node")
        assert len(ids(app, "all")) == 3 and "node" not in str(every.border_title)  # All: every role
        boards.choose("desk")
        await until(pilot, lambda: len(ids(app, "single")) == 2)
        assert str(single.border_title).endswith(" ── nexus") and ids(app, "pipelines")
        boards.choose("spare")  # no role: every build, no role in the title
        await until(pilot, lambda: str(single.border_title).endswith("Pipelines[/]"))
        assert len(ids(app, "single")) == 2 and len(ids(app, "all")) == 3

    drive(open_ctx(), scenario)
