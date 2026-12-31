# SPDX-License-Identifier: Apache-2.0
"""The TUI: the tools of a board and of a command, the programmer of a variant. What does not fit the highlighted board
is greyed, with why: never hidden. Needs [tui]."""

import pytest

pytest.importorskip("textual")

from rich.text import Text  # noqa: E402
from textual.widgets import DataTable  # noqa: E402

from familiar.boards import inventory  # noqa: E402
from familiar.tui.dialogs.board import AddBoardScreen, BoardScreen, ToolsScreen  # noqa: E402
from familiar.tui.info import ActionsScreen  # noqa: E402

from data import ESP2, ESP_ID, ROLES_PROJECT  # noqa: E402
from tui_helpers import drive, highlight, open_board, panel, until  # noqa: E402

FLASH_WITH_TOOLS = ROLES_PROJECT.replace("board = true\n", 'board = true\ntools = ["west", "jlink"]\n', 1).replace(
    'help = "the small one"\n', 'help = "the small one"\nprogrammer = "stlink"\n', 1)
assert FLASH_WITH_TOOLS.count("tools =") == 1 and "programmer" in FLASH_WITH_TOOLS


@pytest.fixture
def tools_lab(lab, home):
    """The lab of the TUI tests; flash needs west and jlink, small is flashed with stlink; desk uses jlink."""
    (home / "work" / "familiar.toml").write_text(FLASH_WITH_TOOLS)
    collection = inventory.load()
    collection["desk"] = inventory.Board("desk", "esp32c6-usb", ESP_ID, tools=("jlink",))
    inventory.save(collection)
    return lab


def cells(app, name, key):
    return dict(panel(app, name).shown)[key]


def test_a_command_that_does_not_fit_the_highlighted_board_is_greyed_with_why(open_ctx, tools_lab):
    async def scenario(app, pilot):
        commands = panel(app, "commands")
        await highlight(app, pilot, "boards", "/dev/ttyUSB0")  # unknown: no tools, any command fits
        assert cells(app, "commands", "flash") == ("flash", "") and not commands.border_title.endswith(")")
        await highlight(app, pilot, "boards", "desk")
        flash = cells(app, "commands", "flash")
        assert [str(c) for c in flash] == ["flash", "(needs west, jlink; desk uses jlink)"]
        assert all(isinstance(c, Text) and str(c.style) == "dim" for c in flash)
        assert cells(app, "commands", "build") == ("build", "")  # no board: never greyed
        assert commands.border_title.endswith(" · for desk (jlink)")
        assert [r[0] for r in commands.rows()] == ["build", "flash", "hello", "two", "say"]  # nothing hidden

    drive(open_ctx(), scenario)


def test_a_variant_of_another_programmer_is_greyed_with_why(open_ctx, tools_lab):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "flash")
        small = cells(app, "variants", "small")
        assert str(small[2]) == "the small one (stlink: not with west, jlink)" and str(small[0].style) == "dim"

    drive(open_ctx(), scenario)


def test_the_details_of_a_command_say_its_tools_and_why_it_does_not_fit(open_ctx, tools_lab):
    async def scenario(app, pilot):
        await highlight(app, pilot, "boards", "desk")
        await highlight(app, pilot, "commands", "flash")
        panel(app, "commands").query_one(DataTable).focus()
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, ActionsScreen))
        lines = app.screen.lines
        assert lines[lines.index("tools: west, jlink") + 1] == "needs west, jlink; desk uses jlink"

    drive(open_ctx(), scenario)


async def save_tools(app, pilot, text, key="enter"):
    """Open desk, Tools, put text in the field and press key: Enter, and the details come back; Esc, and the window
    closes."""
    await open_board(app, pilot, "desk")
    await pilot.click("#tools")
    await until(pilot, lambda: isinstance(app.screen, ToolsScreen))
    app.screen.query_one("Input").value = text
    await pilot.press(key)
    if key == "escape":
        await until(pilot, lambda: len(app.screen_stack) == 1)
    else:
        await until(pilot, lambda: isinstance(app.screen, BoardScreen) and not app.busy)


def test_tools_in_the_details_of_a_board_are_written_taken_away_and_esc_changes_nothing(open_ctx, tools_lab):
    async def scenario(app, pilot):
        await save_tools(app, pilot, "west jlink")
        assert inventory.load()["desk"].tools == ("west", "jlink")
        assert "tools: west, jlink" in app.screen.lines and "board 'desk': tools west, jlink" in app.notified
        await pilot.press("escape")
        await until(pilot, lambda: len(app.screen_stack) == 1)
        await save_tools(app, pilot, "other", key="escape")
        assert inventory.load()["desk"].tools == ("west", "jlink")
        await save_tools(app, pilot, "")
        assert inventory.load()["desk"].tools == ()
        assert "tools: none: any command fits it" in app.screen.lines

    drive(open_ctx(), scenario)


def test_a_board_is_added_with_its_tools(open_ctx, lab):
    async def scenario(app, pilot):
        lab.append(ESP2)
        app.refresh_boards()
        await highlight(app, pilot, "boards", "/dev/ttyACM1")
        panel(app, "boards").query_one(DataTable).focus()
        await pilot.press("a")
        await until(pilot, lambda: isinstance(app.screen, AddBoardScreen))
        app.screen.query_one("#tools").value = "west, jlink"
        await pilot.press(*"bench", "enter")
        await until(pilot, lambda: not app.busy and len(app.screen_stack) == 1)
        assert inventory.load()["bench"].tools == ("west", "jlink")
        assert "board 'bench' added (esp32c6-usb), tools west, jlink" in app.notified

    drive(open_ctx(), scenario)
