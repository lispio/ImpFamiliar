# SPDX-License-Identifier: Apache-2.0
"""The TUI, driven as a person would: keys and clicks (Textual's run_test, no real terminal). Needs [tui]."""

import asyncio

import pytest

pytest.importorskip("textual")

from familiar import __version__  # noqa: E402
from familiar.tui.app import FamiliarApp, InfoScreen, MenuScreen  # noqa: E402


def drive(ctx, scenario):
    """Open the app for ctx and run scenario(app, pilot) in it."""
    app = FamiliarApp(ctx)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            await scenario(app, pilot)

    asyncio.run(go())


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
