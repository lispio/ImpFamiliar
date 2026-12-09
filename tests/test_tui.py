# SPDX-License-Identifier: Apache-2.0
"""The TUI, driven as a person would: keys and clicks (Textual's run_test, no real terminal). Needs [tui]."""

import asyncio

import pytest

pytest.importorskip("textual")

from familiar import __version__, trust  # noqa: E402
from familiar.errors import UsageError  # noqa: E402
from familiar.tui.app import FamiliarApp, InfoScreen, MenuScreen  # noqa: E402
from familiar.tui.ui import ChooseScreen, ConfirmScreen  # noqa: E402

PROJECT = '''[familiar]
format = "v1"

[[commands]]
name = "hello"
help = "say hello"
run = ["echo", "hello"]
'''


def drive(ctx, scenario):
    """Open the app for ctx and run scenario(app, pilot) in it; app.notified: the texts of its notifications."""
    app = FamiliarApp(ctx)
    app.notified, notify = [], app.notify

    def recorded(message, **kwargs):
        app.notified.append(message)
        notify(message, **kwargs)

    app.notify = recorded

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            await scenario(app, pilot)

    asyncio.run(go())


async def until(pilot, condition, tries=100):
    """Wait (a few seconds at most) until condition() holds: a worker thread answers in its own time."""
    for _ in range(tries):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("it did not happen")


def ask_in_worker(app, question):
    """Ask question(ui) in a worker thread, as an action does; its answer (or the error) lands in the list."""
    answers = []

    def job():
        try:
            answers.append(question(app.ctx.ui))
        except UsageError as e:
            answers.append(e)

    app.run_worker(job, thread=True)
    return answers


def test_the_menu_bar_has_its_menus_and_the_profile(open_ctx):
    async def scenario(app, pilot):
        assert [str(b.label) for b in app.query("#menubar Button")] == ["Familiar", "Profile", "Help"]

    drive(open_ctx(), scenario)


def test_q_closes_it(open_ctx):
    async def scenario(app, pilot):
        assert app.return_code is None
        await pilot.press("q")
        await pilot.pause()
        assert app.return_code == 0

    drive(open_ctx(), scenario)


def test_a_click_on_profile_and_its_item_shows_the_profile(open_ctx):
    async def scenario(app, pilot):
        await pilot.click("#menu-profile")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, InfoScreen) and app.screen.title_text == "profile default"
        assert any(line.startswith("chosen by:") and "default" in line for line in app.screen.lines)
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_esc_and_a_click_outside_close_a_menu_without_choosing(open_ctx):
    async def scenario(app, pilot):
        await pilot.click("#menu-help")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        await pilot.click("#menu-help")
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
        app.query_one("#menu-familiar").focus()
        await pilot.press("enter")  # Familiar opens; its first item is highlighted
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, InfoScreen) and f"version {__version__}" in app.screen.lines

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


def trust_from_the_menu(app, pilot):
    """Profile, then its second item: Trust the configuration."""
    async def go():
        await pilot.click("#menu-profile")
        await pilot.pause()
        await pilot.press("down", "enter")
    return go()


def test_trust_from_the_menu_shows_the_commands_and_trusts_after_a_yes(open_ctx, home):
    project_file = home / "work" / "familiar.toml"
    project_file.write_text(PROJECT)

    async def scenario(app, pilot):
        await trust_from_the_menu(app, pilot)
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
        await trust_from_the_menu(app, pilot)
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("escape")
        await until(pilot, lambda: app.busy is None)
        assert not trust.is_trusted("default", project_file)
        assert any("is not trusted" in m for m in app.notified)

    drive(open_ctx(), scenario)


def test_one_action_at_a_time(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(PROJECT)

    async def scenario(app, pilot):
        await trust_from_the_menu(app, pilot)
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        app.action_trust()  # a second one while the first one asks
        assert any("trust is running" in m for m in app.notified)
        await pilot.press("escape")
        await until(pilot, lambda: app.busy is None)

    drive(open_ctx(), scenario)
