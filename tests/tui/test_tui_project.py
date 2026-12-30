# SPDX-License-Identifier: Apache-2.0
"""The TUI: the profile (switching, a new one), the card of the project, a new project configuration, the check of the
configuration and the doctor, the outputs of the commands, the paths, the library. Needs [tui]."""

import threading

import pytest

pytest.importorskip("textual")

from textual.widgets import Button, Checkbox, Input, OptionList, SelectionList, Static, TabbedContent  # noqa: E402

from familiar import actions  # noqa: E402
from familiar.boards import inventory  # noqa: E402
from familiar.common import log  # noqa: E402
from familiar.config import profiles  # noqa: E402
from familiar.tui.dialogs.common import OutputsScreen, ProfileScreen  # noqa: E402
from familiar.tui.dialogs.library import LibraryScreen, LibraryView  # noqa: E402
from familiar.tui.dialogs.paths import PathScreen, PathsScreen  # noqa: E402
from familiar.tui.dialogs.project import NewProjectScreen, ProjectScreen  # noqa: E402
from familiar.tui.info import InfoScreen, Row, Section, tilde  # noqa: E402
from familiar.tui.menu import MENUS, MenuScreen  # noqa: E402
from familiar.tui.ui import ChooseScreen, ConfirmScreen  # noqa: E402
from familiar.utils import context  # noqa: E402

from data import GROUPED, PROJECT  # noqa: E402
from tui_helpers import drive, ended, from_menu, highlight, panel, runs_now, state, until  # noqa: E402


# --- switching the profile ------------------------------------------------------------------------------------------

def test_p_switches_the_profile_of_this_tui_with_its_roles_and_its_log(open_ctx, lab):
    profiles.create("other")
    profiles.set_role("other", "desk", "node")

    async def scenario(app, pilot):
        await pilot.press("p")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == ["default  (in use)", "other"]
        await pilot.press("down", "enter")
        await until(pilot, lambda: app.ctx.profile == "other")
        assert state(app)[0] == "other"
        assert app.ctx.chosen_by == "switched in the TUI"
        desk = [row for row in panel(app, "boards").rows() if row[0] == "desk"][0]
        assert desk[1] == "node"
        assert "tui: profile switched to other" in log.path_of("default").read_text()
        assert "tui: profile switched from default" in log.path_of("other").read_text()

    drive(open_ctx(), scenario)


def test_p_with_a_damaged_profile_tells_why_and_stays_in_the_one_it_had(open_ctx, lab):
    profiles.create("other")

    async def scenario(app, pilot):
        profiles.path_of("other").write_text("x = [")  # after the start: the choice of the profile reads them all
        await pilot.press("p")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == ["default  (in use)", "other"]
        await pilot.press("down", "enter")
        await until(pilot, lambda: any("profile other: " in m and "invalid TOML" in m for m in app.notified))
        assert app.ctx.profile == "default" and len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_the_file_of_the_profile_damaged_meanwhile_is_told_and_the_tui_goes_on(open_ctx, lab):
    async def scenario(app, pilot):
        profiles.path_of("default").write_text("x = [")
        for action in ("profile", "role_help", "role_remove"):
            app.notified.clear()
            await app.run_action(action)
            await pilot.pause()
            assert len(app.notified) == 1 and "invalid TOML" in app.notified[0]
            assert len(app.screen_stack) == 1 and app.is_running

    drive(open_ctx(), scenario)


def test_esc_or_the_same_profile_switches_nothing(open_ctx, lab):
    profiles.create("other")

    async def scenario(app, pilot):
        ctx = app.ctx
        await pilot.press("p")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("escape")
        await pilot.press("p")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("enter")  # default, the one in use
        await pilot.pause()
        assert app.ctx is ctx and len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_no_switch_while_an_action_runs(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        await pilot.press("p")
        assert "run long is running: switch the profile when it ends" in app.notified
        assert not isinstance(app.screen, ChooseScreen)
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


# --- a new profile --------------------------------------------------------------------------------------------------

async def new_profile(app, pilot, name, project="", config=""):
    """Profile, Create a profile, its fields filled in and sent with Enter."""
    await from_menu(app, pilot, "profile_create")
    await until(pilot, lambda: isinstance(app.screen, ProfileScreen))
    await pilot.pause()
    for key, value in (("name", name), ("project", project), ("config", config)):
        app.screen.query_one(f"#{key}", Input).value = value
    await pilot.press("enter", "enter", "enter")


def test_create_a_profile_and_switch_to_it_after_a_yes(open_ctx, home):
    theirs = home / "theirs"
    theirs.mkdir()
    (theirs / "lab.toml").write_text(PROJECT)

    async def scenario(app, pilot):
        assert app.ctx.project is None
        await new_profile(app, pilot, "lab", str(theirs), str(theirs / "lab.toml"))
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert profiles.load("lab")["profile"] == {"project": str(theirs.resolve()),
                                                   "config": str((theirs / "lab.toml").resolve())}
        assert "profile 'lab' created" in app.notified
        assert app.ctx.profile == "default"  # not before the answer
        await pilot.press("y")
        await until(pilot, lambda: app.ctx.profile == "lab")
        assert [r[0] for r in panel(app, "commands").rows()] == ["hello"]
        text = log.path_of("default").read_text()
        assert "profile created: lab" in text and str(theirs) not in text

    drive(open_ctx(), scenario)


def test_create_a_profile_with_a_name_only_and_stay(open_ctx):
    async def scenario(app, pilot):
        await new_profile(app, pilot, "lab")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("n")
        await pilot.pause()
        assert app.ctx.profile == "default" and len(app.screen_stack) == 1
        assert profiles.exists("lab") and not profiles.load("lab").get("profile")

    drive(open_ctx(), scenario)


def test_a_profile_that_cannot_be_created_keeps_what_was_typed(open_ctx, home):
    async def scenario(app, pilot):
        await new_profile(app, pilot, "lab", str(home / "nowhere"))
        await until(pilot, lambda: any("no such folder" in m for m in app.notified))
        await until(pilot, lambda: isinstance(app.screen, ProfileScreen))
        await pilot.pause()
        assert app.screen.query_one("#name", Input).value == "lab"
        assert app.screen.query_one("#project", Input).value == str(home / "nowhere")
        assert not profiles.exists("lab")
        app.screen.query_one("#name", Input).value = "default"
        app.screen.query_one("#project", Input).value = ""
        await pilot.press("enter", "enter", "enter")
        await until(pilot, lambda: "profile 'default' already exists" in app.notified)

    drive(open_ctx(), scenario)


def test_esc_creates_no_profile(open_ctx):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "profile_create")
        await until(pilot, lambda: isinstance(app.screen, ProfileScreen))
        await pilot.press("l", "a", "b", "escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1 and profiles.names() == ["default"]

    drive(open_ctx(), scenario)


def test_a_profile_is_created_while_an_action_runs_but_no_switch_is_offered(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        await new_profile(app, pilot, "lab")
        await until(pilot, lambda: "profile 'lab' created; run long is running: switch to it when it ends (p)"
                    in app.notified)
        assert profiles.exists("lab") and len(app.screen_stack) == 1
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


# --- the card of the project ----------------------------------------------------------------------------------------

CARD = PROJECT + """
[project]
name = "Imp Lab"
notes = "notes.txt"

[[devices]]
name = "nexus"
group = "hub"

[[devices]]
name = "th1"
help = "temperature [x] and humidity"
group = "nodes"
parts = ["AHT10 sensor"]
wiring = "th1.txt"
"""
WIDE = "XIAO D4 " + "-" * 150 + " SDA"


@pytest.fixture
def card(home):
    (home / "work" / "familiar.toml").write_text(CARD)
    (home / "work" / "notes.txt").write_text("FLASHING\n  hold BOOT [x]\n")
    (home / "work" / "th1.txt").write_text(WIDE + "\n")
    return home / "work"


async def open_card(app, pilot):
    await from_menu(app, pilot, "project")
    await until(pilot, lambda: isinstance(app.screen, ProjectScreen))
    await pilot.pause()
    return app.screen


def test_the_card_has_a_tab_for_each_part_with_something_in_it(open_ctx, card):
    async def scenario(app, pilot):
        screen = await open_card(app, pilot)
        assert screen.title_text == "project Imp Lab"
        assert [s.title for s in screen.sections] == ["Overview", "Devices", "Parts", "Notes"]  # no roles, no docs
        assert "AHT10 sensor: th1" in screen.lines and "FLASHING\n  hold BOOT [x]" in screen.lines
        assert screen.focused.id == "close"

    drive(open_ctx(), scenario)


def test_enter_on_a_device_shows_its_parts_and_its_wiring_unbroken(open_ctx, card):
    async def scenario(app, pilot):
        screen = await open_card(app, pilot)
        await pilot.press("right")
        await until(pilot, lambda: isinstance(screen.focused, OptionList))
        await pilot.press("down", "enter")  # from nexus, over the heading of the group, to th1
        await until(pilot, lambda: app.screen is not screen)
        await pilot.pause()
        assert app.screen.title_text == "device th1"
        assert "AHT10 sensor" in app.screen.lines and WIDE in app.screen.lines
        drawing = app.screen.query_one("HorizontalScroll")
        assert drawing.query_one(Static).region.height == 1  # one line, however wide
        await pilot.press("right")
        await pilot.pause()
        assert drawing.scroll_x == 10
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen is screen  # back on the card, on the devices
        await pilot.press("right")
        await until(pilot, lambda: screen.focused.id == "close")

    drive(open_ctx(), scenario)


def test_the_card_tells_about_a_file_that_is_not_there(open_ctx, card):
    (card / "notes.txt").unlink()

    async def scenario(app, pilot):
        screen = await open_card(app, pilot)
        assert f"warning: notes.txt: no such file in {tilde(card)}" in screen.lines
        assert "Notes" not in [s.title for s in screen.sections]

    drive(open_ctx(), scenario)


def test_without_a_project_the_card_says_so(open_ctx):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "project")
        await until(pilot, lambda: any("no project configuration" in m for m in app.notified))
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


# --- a new project configuration -------------------------------------------------------------------------------------

async def new_project(app, pilot, folder=None):
    """Project, Create a configuration; folder typed in place of the one given, then Enter."""
    await from_menu(app, pilot, "project_create")
    await until(pilot, lambda: isinstance(app.screen, NewProjectScreen))
    await pilot.pause()
    if folder is not None:
        app.screen.query_one(Input).value = str(folder)
    await pilot.press("enter")


def test_a_new_configuration_is_used_by_this_tui_at_once(open_ctx, home):
    async def scenario(app, pilot):
        assert panel(app, "commands").rows() == []
        await new_project(app, pilot)  # the folder the TUI was started in
        await until(pilot, lambda: app.ctx.project is not None)
        assert app.ctx.project_path == home / "work" / "familiar.toml"
        assert [r[0] for r in panel(app, "commands").rows()] == ["hello"]
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_a_configuration_for_another_folder_offers_a_profile_filled_in(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(PROJECT)
    other = home / "my lab"
    other.mkdir()

    async def scenario(app, pilot):
        await new_project(app, pilot, other)
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert (other / "familiar.toml").is_file()
        await pilot.press("y")
        await until(pilot, lambda: isinstance(app.screen, ProfileScreen))
        await pilot.pause()
        assert app.screen.query_one("#name", Input).value == "my-lab"
        await pilot.press("enter", "enter", "enter")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))  # switch to it?
        await pilot.press("y")
        await until(pilot, lambda: app.ctx.profile == "my-lab")
        assert app.ctx.project_path == other / "familiar.toml"

    drive(open_ctx(), scenario)


def test_a_file_that_is_there_stays_and_the_dialog_comes_back(open_ctx, home):
    path = home / "work" / "familiar.toml"
    path.write_text(PROJECT)

    async def scenario(app, pilot):
        await new_project(app, pilot, home / "work")
        await until(pilot, lambda: any("is there already" in m for m in app.notified))
        await until(pilot, lambda: isinstance(app.screen, NewProjectScreen))
        await pilot.pause()
        assert app.screen.query_one(Input).value == str(home / "work") and path.read_text() == PROJECT
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


# --- doctor, config check: the files read again ---------------------------------------------------------------------

def test_check_the_configuration_reads_the_files_again_and_the_tui_uses_them(open_ctx, home):
    project_file = home / "work" / "familiar.toml"
    project_file.write_text(PROJECT)

    async def scenario(app, pilot):
        assert [r[0] for r in panel(app, "commands").rows()] == ["hello"]
        project_file.write_text(PROJECT + '\n[[commands]]\nname = "bye"\nrun = ["echo", "bye"]\n')
        await from_menu(app, pilot, "config_check")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "configuration"
        assert app.screen.lines[:2] == ["profile: default", "chosen by default"]
        assert app.screen.lines[-1] == "configuration OK"
        await pilot.press("escape")
        await pilot.pause()
        assert [r[0] for r in panel(app, "commands").rows()] == ["hello", "bye"]

    drive(open_ctx(), scenario)


def test_the_configuration_shows_its_files_and_its_paths_in_tabs(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(GROUPED)

    async def scenario(app, pilot):
        await from_menu(app, pilot, "config_check")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        tabs = app.screen.query_one(TabbedContent)
        await until(pilot, lambda: tabs.active_pane is not None)
        assert [section.title for section in app.screen.sections] == ["Files", "Paths"]
        first = tabs.active
        await pilot.press("right")
        await until(pilot, lambda: tabs.active != first)
        await pilot.press("left")
        await until(pilot, lambda: tabs.active == first)
        await pilot.press("enter")  # Close has the focus in every tab
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_a_long_window_scrolls_and_its_close_button_stays_in_sight(open_ctx):
    async def scenario(app, pilot):
        app.push_screen(InfoScreen("long", [Section("ONE", tuple(Row(f"r{i}", i) for i in range(60)))], ("done", "ok")))
        await pilot.pause()
        text, close = app.screen.query_one("VerticalScroll"), app.screen.query_one(Button)
        assert close.region.bottom <= app.size.height and text.max_scroll_y > 0
        await pilot.press("pagedown")
        await pilot.pause()
        assert text.scroll_y == 10

    drive(open_ctx(), scenario)


def test_the_home_folder_is_shown_as_a_tilde(monkeypatch):
    monkeypatch.setenv("HOME", "/home/you")
    assert tilde("/home/you/src/x.toml") == "~/src/x.toml"
    assert tilde("path builds: /home/you/build does not exist") == "path builds: ~/build does not exist"
    assert tilde("/home/you2/x /mnt/home/you/x") == "/home/you2/x /mnt/home/you/x"


def test_a_wrong_file_is_told_and_the_tui_goes_on_with_what_it_had(open_ctx, home):
    project_file = home / "work" / "familiar.toml"
    project_file.write_text(PROJECT)

    async def scenario(app, pilot):
        ctx = app.ctx
        project_file.write_text(PROJECT + "\n[[commands]\n")
        await from_menu(app, pilot, "config_check")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "check the configuration"
        assert app.screen.lines[0].startswith("problem: ") and "familiar.toml" in app.screen.lines[0]
        assert app.screen.lines[-1] == "the TUI goes on with the configuration it had"
        assert app.ctx is ctx and [r[0] for r in panel(app, "commands").rows()] == ["hello"]

    drive(open_ctx(), scenario)


def test_the_doctor_from_the_menu_shows_its_findings_and_the_counts(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(PROJECT)

    async def scenario(app, pilot):
        await from_menu(app, pilot, "doctor")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "doctor"
        last = app.screen.lines[-1]
        assert last == "all OK" or " to look at: " in last
        assert any(line.startswith("ok: ") for line in app.screen.lines)

    drive(open_ctx(), scenario)


def test_no_check_while_an_action_runs(open_ctx, runs):
    async def scenario(app, pilot):
        ctx = app.ctx
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        app.action_config_check()
        app.action_doctor()
        await pilot.pause()
        assert "run long is running: check the configuration when it ends" in app.notified
        assert "run long is running: run the doctor when it ends" in app.notified
        assert app.ctx is ctx and len(app.screen_stack) == 1
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


# --- the outputs of the commands --------------------------------------------------------------------------------------

async def outputs_dialog(app, pilot):
    """The dialog with the outputs, from the menu Project."""
    await from_menu(app, pilot, "outputs")
    await until(pilot, lambda: isinstance(app.screen, OutputsScreen) and not app.busy)
    return app.screen


@pytest.fixture
def builds(runs):
    """The folder of the builds of runs: small (1 MiB) and big (empty)."""
    (runs / "build" / "big").mkdir()
    return runs / "build"


def test_an_output_ticked_is_removed_after_a_yes_and_the_panel_shows_it(open_ctx, builds):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "build")
        assert panel(app, "variants").rows()[0][1].startswith("built ")
        screen = await outputs_dialog(app, pilot)
        assert [line.split("  ")[0] for line in screen.lines] == ["build small", "build big"]
        assert screen.query_one("#remove").disabled  # nothing is ticked at first
        screen.query_one(SelectionList).select(0)
        await pilot.pause()
        await pilot.click("#remove")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Remove these 1 folder(s) (1.0 MiB)? This cannot be undone."
        await pilot.press("y")
        await until(pilot, lambda: "removed 1 folder(s), 1.0 MiB" in app.notified)
        assert not (builds / "small").exists() and (builds / "big").exists()
        assert panel(app, "variants").rows()[0][:2] == ["small", "-"]

    drive(open_ctx(), scenario)


def test_select_all_takes_every_output_but_a_no_or_esc_removes_nothing(open_ctx, builds):
    async def scenario(app, pilot):
        await outputs_dialog(app, pilot)
        await pilot.click("#all")
        await pilot.press("escape")  # the dialog closes: nothing is asked
        await pilot.pause()
        assert len(app.screen_stack) == 1 and not app.busy
        for answer in ("n", "y"):
            await outputs_dialog(app, pilot)
            await pilot.click("#all")
            await pilot.pause()
            await pilot.click("#remove")
            await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
            assert app.screen.question.startswith("Remove these 2 folder(s)")
            assert (builds / "small").exists() and (builds / "big").exists()
            await pilot.press(answer)
            await until(pilot, lambda: not app.busy and len(app.screen_stack) == 1)
        assert list(builds.iterdir()) == []

    drive(open_ctx(), scenario)


def test_without_outputs_there_is_no_dialog(open_ctx, runs):
    (runs / "build" / "small" / "image.bin").unlink()
    (runs / "build" / "small").rmdir()

    async def scenario(app, pilot):
        await from_menu(app, pilot, "outputs")
        await until(pilot, lambda: "no outputs" in app.notified)
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_no_outputs_dialog_while_a_command_runs_but_a_monitor_does_not_matter(open_ctx, builds, board_writes):
    board_writes()

    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        app.action_outputs()
        await pilot.pause()
        assert "run long is running: see the outputs when it ends" in app.notified and len(app.screen_stack) == 1
        await pilot.press("s")
        await ended(pilot, app)
        await pilot.press("m")
        await until(pilot, lambda: app.busy == "monitor desk")
        app.action_outputs()
        await until(pilot, lambda: isinstance(app.screen, OutputsScreen))
        await pilot.press("escape")
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


# --- the paths -------------------------------------------------------------------------------------------------------

async def change_path(app, pilot, name, value):
    """In the list of the paths: choose name (None: a new one, scripts), write value, Enter."""
    await until(pilot, lambda: isinstance(app.screen, PathsScreen))
    names = [f.name for f in app.screen.folders]
    app.screen.query_one("OptionList").highlighted = names.index(name) if name else len(names)
    await pilot.press("enter")
    await until(pilot, lambda: isinstance(app.screen, PathScreen))
    if name is None:
        app.screen.query_one("#name").value = "scripts"
    app.screen.query_one("#folder").value = value
    app.screen.query_one("#folder").focus()
    await pilot.press("enter")


def folder(app, name):
    """(the folder, where it is set) as the list of the paths says now."""
    return next((f.path, f.source) for f in app.screen.folders if f.name == name)


def test_a_folder_changed_in_the_profile_is_used_at_once_and_an_empty_one_is_the_project_again(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(GROUPED)
    mine, before = (home / "mine").resolve(), str((home / "work" / "tools").resolve())
    mine.mkdir()

    async def scenario(app, pilot):
        await from_menu(app, pilot, "paths")
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert folder(app, "scripts") == (before, "project") and app.screen.lines[-1] == "+ new path"
        await change_path(app, pilot, "scripts", str(mine))
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert folder(app, "scripts") == (str(mine), "profile")
        assert app.screen.query_one("OptionList").highlighted == 1  # where it was: builds, scripts, ...
        assert profiles.load("default")["paths"] == {"scripts": str(mine)}
        assert actions.act_run.command(app.ctx, "check")["paths"][0]["from"] == "profile"
        await change_path(app, pilot, "scripts", "")
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert folder(app, "scripts") == (before, "project")

    drive(open_ctx(), scenario)


def test_a_new_path_without_a_project_and_a_wrong_one_comes_back_as_typed(open_ctx, home):
    mine = (home / "mine").resolve()
    mine.mkdir()

    async def scenario(app, pilot):
        await from_menu(app, pilot, "paths")
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert [f.name for f in app.screen.folders] == ["save", "history", "archive"]
        await change_path(app, pilot, None, str(home / "nope"))
        await until(pilot, lambda: any("no such folder" in m for m in app.notified))
        await until(pilot, lambda: isinstance(app.screen, PathScreen))
        assert app.screen.query_one("#name").value == "scripts"
        assert app.screen.query_one("#folder").value == str(home / "nope")
        app.screen.query_one("#folder").value = str(mine)
        app.screen.query_one("#folder").focus()
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert folder(app, "scripts") == (str(mine), "profile")

    drive(open_ctx(), scenario)


def test_the_save_folder_is_changed_in_the_user_configuration_and_used_at_once(open_ctx, home):
    logs = (home / "logs").resolve()
    logs.mkdir()

    async def scenario(app, pilot):
        await from_menu(app, pilot, "paths")
        await change_path(app, pilot, "save", str(logs))
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert folder(app, "save") == (str(logs), "user config") and app.ctx.save_folder == logs
        await change_path(app, pilot, "save", "")
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        assert folder(app, "save")[1] == "default" and app.ctx.save_folder is None

    drive(open_ctx(), scenario)


def test_the_folder_of_the_history_waits_for_the_end_of_the_actions(open_ctx):
    async def scenario(app, pilot):
        release = threading.Event()
        app.work("test", lambda ctx: release.wait(5), lambda result: None)
        await from_menu(app, pilot, "paths")
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        app.screen.query_one("OptionList").highlighted = 1
        await pilot.press("enter")
        await until(pilot, lambda: "test is running: change the path history when it ends" in app.notified)
        await until(pilot, lambda: isinstance(app.screen, PathsScreen))
        release.set()
        await until(pilot, lambda: not app.running)

    drive(open_ctx(), scenario)


# --- the library ----------------------------------------------------------------------------------------------------

LIBRARY_PROJECT = PROJECT + '''
[project]
name = "Imp Lab"

[[devices]]
name = "headless"
help = "the hub"
parts = ["AHT10 sensor", "SD card [reader]"]
wiring = "headless.txt"
'''


@pytest.fixture
def library(home):
    """A project with one device and its modules, and three boards; only desk has a role."""
    (home / "work" / "familiar.toml").write_text(LIBRARY_PROJECT)
    inventory.save({name: inventory.Board(name, "xiao-esp32c6", f"SECRET-{name}")
                    for name in ("xiao-1", "xiao-2", "desk")})
    profiles.ensure_default()
    profiles.set_role("default", "desk", "sample")


async def open_library(app, pilot, in_tab=False):
    await pilot.press("f2")
    await until(pilot, lambda: isinstance(app.screen, MenuScreen))
    await pilot.press(*["down"] * [title for title, _ in MENUS].index("Library"), "enter")
    await until(pilot, lambda: isinstance(app.tab.view, LibraryView) if in_tab
                else isinstance(app.screen, LibraryScreen))
    await pilot.pause()


def library_rows(app, kind, where=None):
    shown = (where or app.screen).query_one(f"#{kind}-list", OptionList)
    return [str(shown.get_option_at_index(i).prompt) for i in range(shown.option_count)]


def test_the_library_has_the_boards_and_the_modules_in_a_tab_each(open_ctx, library):
    async def scenario(app, pilot):
        await open_library(app, pilot)
        assert library_rows(app, "boards") == ["desk    xiao-esp32c6  Imp Lab (sample)", "xiao-1  xiao-esp32c6",
                                               "xiao-2  xiao-esp32c6"]
        await pilot.press("enter")
        await until(pilot, lambda: type(app.screen) is InfoScreen)
        assert "profile default: sample" in app.screen.lines and "SECRET" not in "".join(app.screen.lines)
        await pilot.press("escape")
        await until(pilot, lambda: isinstance(app.screen, LibraryScreen))
        await pilot.press("right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "modules")
        await pilot.press("down", "enter")
        await until(pilot, lambda: type(app.screen) is InfoScreen)
        assert app.screen.title_text == "module SD card [reader]"
        assert "headless: the hub" in app.screen.lines and "wiring: headless.txt" in app.screen.lines

    drive(open_ctx(), scenario)


def test_the_search_of_the_library_is_for_both_tabs(open_ctx, library):
    async def scenario(app, pilot):
        await open_library(app, pilot)
        await pilot.press("slash", *"LAB")  # any case; a project too
        await until(pilot, lambda: library_rows(app, "boards") == ["desk    xiao-esp32c6  Imp Lab (sample)"])
        assert len(library_rows(app, "modules")) == 2
        await pilot.press(*"zz", "enter")  # nothing to open
        await until(pilot, lambda: library_rows(app, "modules") == ["nothing found"])
        assert isinstance(app.screen, LibraryScreen)
        await pilot.press("slash", *["backspace"] * 5)  # Enter went back to the list
        await until(pilot, lambda: len(library_rows(app, "boards")) == 3)

    drive(open_ctx(), scenario)


def test_the_box_tab_keeps_the_library_in_a_tab_of_its_own_and_esc_closes_it(open_ctx, library):
    async def scenario(app, pilot):
        await open_library(app, pilot)
        app.screen.query_one("#in-tab", Checkbox).value = True
        await until(pilot, lambda: app.views_in_tab == ("library",))
        assert 'views_in_tab = ["library"]' in context.user_file().read_text()
        await pilot.press("escape")
        await until(pilot, lambda: not isinstance(app.screen, LibraryScreen))
        await open_library(app, pilot, in_tab=True)
        view = app.tab.view
        assert app.tab.name == "library" and len(app.screen_stack) == 1 and view.query_one("#in-tab").value
        await pilot.press("slash", *"lab", "enter")  # / in the tab too; Enter: back to the list
        await until(pilot, lambda: library_rows(app, "boards", view) == ["desk    xiao-esp32c6  Imp Lab (sample)"])
        await pilot.press("escape")
        await until(pilot, lambda: len(app.tabs) == 1 and app.tab is app.tabs[0])

    drive(open_ctx(), scenario)


def test_the_library_warns_of_a_project_that_cannot_be_read(open_ctx, library, home):
    (home / "other").mkdir()
    (home / "other" / "familiar.toml").write_text("not toml [")
    profiles.create("broken", home / "other")

    async def scenario(app, pilot):
        await open_library(app, pilot)
        assert len(library_rows(app, "boards")) == 3
        warnings = app.screen.query_one("#warnings").query(Static)
        assert "profile broken: " in str(warnings.first().content)

    drive(open_ctx(), scenario)
