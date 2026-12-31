# SPDX-License-Identifier: Apache-2.0
"""The TUI, driven as a person would: keys and clicks (Textual's run_test, no real terminal). Needs [tui].

This file: the menu, the top bar, the questions of the actions as dialogs, the trust. The other parts of the TUI are
in the other test_tui_*.py files of this folder; their fixtures are in conftest.py, what they do often in
tui_helpers.py."""

import threading

import pytest

pytest.importorskip("textual")

from textual.widgets import Button, DataTable  # noqa: E402

from familiar import __version__  # noqa: E402
from familiar.common.errors import UsageError  # noqa: E402
from familiar.config import trust  # noqa: E402
from familiar.tui.dialogs.project import ProjectScreen  # noqa: E402
from familiar.tui.info import InfoScreen  # noqa: E402
from familiar.tui.menu import MENUS, MenuScreen  # noqa: E402
from familiar.tui.ui import ChooseScreen, ConfirmScreen  # noqa: E402

from data import CH, PROJECT  # noqa: E402
from tui_helpers import ask_in_worker, drive, from_menu, panel, state, until  # noqa: E402


def test_every_item_of_the_menu_is_an_action_of_the_app(open_ctx):
    async def scenario(app, pilot):
        for title, items in MENUS:
            for action in [items] if isinstance(items, str) else [name for name, _ in items]:
                assert hasattr(app, f"action_{action}"), f"{title}: {action}"

    drive(open_ctx(), scenario)


def test_the_top_bar_says_the_profile_the_project_the_boards_and_what_runs(open_ctx, lab):
    async def scenario(app, pilot):
        assert state(app) == ["default", "work", "2 boards"]
        lab.remove(CH)  # unplugged
        release = threading.Event()
        app.work("test", lambda ctx: release.wait(5), lambda result: None)
        app.refresh_boards()
        assert state(app) == ["default", "work", "1 board", "1 running"]
        release.set()
        await until(pilot, lambda: state(app) == ["default", "work", "1 board"])

    drive(open_ctx(), scenario)


def test_a_narrow_top_bar_leaves_out_the_boards_then_the_project(open_ctx, lab):
    async def scenario(app, pilot):
        await pilot.resize_terminal(50, 24)
        assert state(app) == ["default", "work"]
        await pilot.resize_terminal(40, 24)
        assert state(app) == ["default"]
        await pilot.resize_terminal(28, 24)
        assert state(app) == [] and str(app.query_one("#bar-tab-0", Button).label) == "│ 0: Main"

    drive(open_ctx(), scenario)


def test_a_click_on_the_profile_and_on_the_project_in_the_top_bar(open_ctx, lab):
    async def scenario(app, pilot):
        await pilot.click("#bar-profile")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("escape")
        await pilot.pause()
        await pilot.click("#bar-project")
        await until(pilot, lambda: isinstance(app.screen, ProjectScreen))

    drive(open_ctx(), scenario)


def test_nothing_is_refreshed_while_the_app_closes_and_its_widgets_go(open_ctx, lab):
    async def scenario(app, pilot):
        app._running = False  # as Textual does first when it closes; then the tables go, before their panels
        for name in ("boards", "commands", "variants"):
            await panel(app, name).query_one(DataTable).remove()
        app.refresh_boards()
        app.refresh_panels()
        app.show_variants("build")

    drive(open_ctx(), scenario)


def test_q_closes_it(open_ctx):
    async def scenario(app, pilot):
        assert app.return_code is None
        await pilot.press("q")
        await pilot.pause()
        assert app.return_code == 0

    drive(open_ctx(), scenario)


def test_clicks_in_the_menu_show_the_profile(open_ctx):
    async def scenario(app, pilot):
        await pilot.click("#bar-menu")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)
        await pilot.click("#titles", offset=(3, 2))  # Profile: the second one, under the border
        await pilot.pause()
        await pilot.click("#items", offset=(3, 1))  # its first item
        await pilot.pause()
        assert isinstance(app.screen, InfoScreen) and app.screen.title_text == "profile default"
        assert any(line.startswith("chosen by:") and "default" in line for line in app.screen.lines)
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_esc_goes_back_in_the_menu_then_closes_it_and_a_click_outside_closes_it(open_ctx):
    async def scenario(app, pilot):
        await pilot.press("f2", "down", "right")
        await pilot.pause()
        assert app.screen.query_one("#items").has_focus
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen.query_one("#titles").has_focus and app.screen.query_one("#titles").highlighted == 1
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        await pilot.click("#bar-menu")
        await pilot.pause()
        await pilot.click(offset=(60, 15))
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_the_keyboard_alone_reaches_every_item(open_ctx):
    async def scenario(app, pilot):
        await pilot.press("f1")
        await pilot.pause()
        assert isinstance(app.screen, InfoScreen) and app.screen.title_text == "keys"
        await pilot.press("enter")  # Close has the focus
        await pilot.pause()
        app.query_one("#bar-menu").focus()
        await pilot.press("enter")  # the menu opens
        await pilot.press("end", "up", "enter", "down", "enter")  # Help, About familiar
        await pilot.pause()
        assert isinstance(app.screen, InfoScreen) and f"version: {__version__}" in app.screen.lines

    drive(open_ctx(), scenario)


# --- the questions of the actions as dialogs (TuiUi) ---------------------------------------------------------------

def confirm_with(open_ctx, *keys):
    """The answer of a confirm dialog after the keys (none: Enter on the button with the focus)."""
    found = {}

    async def scenario(app, pilot):
        answers = ask_in_worker(app, lambda ui: ui.confirm("Flash it?", ["board desk: a warning"]))
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        found["details"] = app.screen.details
        await pilot.press(*(keys or ("enter",)))
        await until(pilot, lambda: answers)
        found["answer"] = answers[0]

    drive(open_ctx(), scenario)
    return found


def test_a_confirm_dialog_shows_the_details_and_no_has_the_focus(open_ctx):
    found = confirm_with(open_ctx)
    assert found == {"details": ["board desk: a warning"], "answer": False}


def test_esc_and_n_are_no_y_and_the_yes_button_are_yes(open_ctx):
    assert confirm_with(open_ctx, "escape")["answer"] is False
    assert confirm_with(open_ctx, "n")["answer"] is False
    assert confirm_with(open_ctx, "y")["answer"] is True
    assert confirm_with(open_ctx, "tab", "enter")["answer"] is True  # Tab: from No to Yes


def test_yes_given_on_purpose_asks_nothing(open_ctx):
    async def scenario(app, pilot):
        answers = ask_in_worker(app, lambda ui: ui.confirm("Flash it?", yes=True))
        await until(pilot, lambda: answers)
        assert answers == [True] and len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_choose_gives_the_index_and_esc_is_no_answer(open_ctx):
    async def scenario(app, pilot):
        answers = ask_in_worker(app, lambda ui: ui.choose("Which board?", ["desk", "bench"], "use --board"))
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("down", "enter")
        await until(pilot, lambda: answers)
        assert answers == [1]
        answers = ask_in_worker(app, lambda ui: ui.choose("Which board?", ["desk", "bench"], "use --board"))
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("escape")
        await until(pilot, lambda: answers)
        assert isinstance(answers[0], UsageError) and "no answer" in str(answers[0])

    drive(open_ctx(), scenario)


def test_trust_from_the_menu_shows_the_commands_and_trusts_after_a_yes(open_ctx, home):
    project_file = home / "work" / "familiar.toml"
    project_file.write_text(PROJECT)

    async def scenario(app, pilot):
        await from_menu(app, pilot, "trust")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert any("echo hello" in line for line in app.screen.details)
        await pilot.press("y")
        await until(pilot, lambda: app.busy is None)
        assert trust.is_trusted("default", project_file)

    drive(open_ctx(), scenario)


def test_a_no_trusts_nothing_and_its_error_is_shown(open_ctx, home):
    project_file = home / "work" / "familiar.toml"
    project_file.write_text(PROJECT)

    async def scenario(app, pilot):
        await from_menu(app, pilot, "trust")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("escape")
        await until(pilot, lambda: app.busy is None)
        assert not trust.is_trusted("default", project_file)
        assert any("is not trusted" in m for m in app.notified)

    drive(open_ctx(), scenario)


def test_one_action_at_a_time(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(PROJECT)

    async def scenario(app, pilot):
        await from_menu(app, pilot, "trust")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        app.action_trust()  # a second one while the first one asks
        assert any("trust is running" in m for m in app.notified)
        await pilot.press("escape")
        await until(pilot, lambda: app.busy is None)

    drive(open_ctx(), scenario)
