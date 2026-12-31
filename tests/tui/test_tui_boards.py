# SPDX-License-Identifier: Apache-2.0
"""The TUI: adding a board and its role, linked devices and the ports of a board, the roles, removing a board.
Needs [tui]."""

import pytest

pytest.importorskip("textual")

from textual.widgets import Button, DataTable, Input, SelectionList  # noqa: E402

from familiar.boards import inventory  # noqa: E402
from familiar.common import log  # noqa: E402
from familiar.config import profiles  # noqa: E402
from familiar.tui.dialogs.board import (AddBoardScreen, BoardScreen, ExtraRolesScreen, LinkScreen,  # noqa: E402
                                        PortScreen, RoleDefScreen, RoleScreen)
from familiar.tui.info import InfoScreen  # noqa: E402
from familiar.tui.ui import ChooseScreen, ConfirmScreen  # noqa: E402

from data import ESP2, ROLES_PROJECT  # noqa: E402
from tui_helpers import drive, from_menu, highlight, open_board, panel, until  # noqa: E402


# --- adding a board, its role -----------------------------------------------------------------------------------------

async def add_dialog(app, pilot, lab):
    """A new board plugged in (it presents itself), highlighted, and a: the dialog to add it."""
    lab.append(ESP2)
    app.refresh_boards()
    await highlight(app, pilot, "boards", "/dev/ttyACM1")
    await pilot.press("a")
    await until(pilot, lambda: isinstance(app.screen, AddBoardScreen))
    return app.screen


def test_a_adds_the_new_board_with_a_role_chosen_with_what_it_means(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await add_dialog(app, pilot, lab)
        prompts = [str(o.prompt) for o in screen.query_one("OptionList").options]
        assert prompts == ["(no role)", "nexus: the hub", "node", "+ new role"]
        await pilot.press(*"bench")
        await pilot.press("tab", "down", "down", "enter")  # to the roles: node
        await until(pilot, lambda: not app.busy and len(app.screen_stack) == 1)
        assert inventory.load()["bench"].id == "AA:BB:CC:00:00:02"
        assert profiles.roles("default")["bench"] == "node"
        assert "board 'bench' added (esp32c6-usb), role node" in app.notified
        assert ["bench", "node", "ttyACM1", "", "", "esp32c6-usb"] in panel(app, "boards").rows()

    drive(open_ctx(), scenario)


def test_enter_in_the_name_adds_it_without_a_role(open_ctx, lab):
    async def scenario(app, pilot):
        await add_dialog(app, pilot, lab)
        await pilot.press(*"bench", "enter")
        await until(pilot, lambda: not app.busy and "bench" in inventory.load())
        assert "bench" not in profiles.roles("default")

    drive(open_ctx(), scenario)


def test_a_wrong_name_adds_nothing_and_says_why_and_esc_adds_nothing(open_ctx, lab):
    async def scenario(app, pilot):
        await add_dialog(app, pilot, lab)
        await pilot.press(*"my board", "enter")
        await until(pilot, lambda: not app.busy and len(app.screen_stack) == 1)
        assert any("invalid board name 'my board'" in m for m in app.notified)
        await pilot.press("a")
        await until(pilot, lambda: isinstance(app.screen, AddBoardScreen))
        await pilot.press(*"bench", "escape")
        await pilot.pause()
        assert set(inventory.load()) == {"desk", "old"}

    drive(open_ctx(), scenario)


def test_a_name_that_looks_like_a_mac_is_added_with_a_warning(open_ctx, lab):
    async def scenario(app, pilot):
        await add_dialog(app, pilot, lab)
        await pilot.press(*"aabbcc000002", "enter")
        await until(pilot, lambda: not app.busy and "aabbcc000002" in inventory.load())
        assert any("looks like an identifier" in m for m in app.notified)

    drive(open_ctx(), scenario)


def test_a_on_a_known_board_or_one_without_a_type_only_says_why(open_ctx, lab):
    async def scenario(app, pilot):
        await pilot.press("a")  # desk is highlighted
        assert "board 'desk' is in your collection already" in app.notified
        await highlight(app, pilot, "boards", "/dev/ttyUSB0")
        await pilot.press("a")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert any("no board type for USB 1a86:7523" in m for m in app.notified)

    drive(open_ctx(), scenario)


CH_ID = "11:22:33:44:55:66"
CH_TYPES = f'''
[[types]]
name = "ch340"
help = "a board with a CH340"
vid = "1a86"
pid = "7523"
id = "ask"
id_hint = "esptool --port {{port}} read-mac"
read_id = ["echo", "MAC: {CH_ID}"]
'''


@pytest.fixture
def ch340(lab, home):
    """lab with a type for the board that does not present itself."""
    (home / "work" / "familiar.toml").write_text(ROLES_PROJECT + CH_TYPES)
    return lab


async def add_ch340(app, pilot):
    await highlight(app, pilot, "boards", "/dev/ttyUSB0")
    await pilot.press("a")
    await until(pilot, lambda: isinstance(app.screen, AddBoardScreen))
    return app.screen


def test_a_board_that_does_not_present_itself_is_added_with_the_identifier_given(open_ctx, ch340):
    async def scenario(app, pilot):
        await add_ch340(app, pilot)
        await pilot.press(*"bench", "enter")  # to the identifier, nothing is added yet
        await pilot.press(*CH_ID, "enter")
        await until(pilot, lambda: not app.busy and "bench" in inventory.load())
        assert (inventory.load()["bench"].type, inventory.load()["bench"].id) == ("ch340", CH_ID)
        assert not any(CH_ID in m for m in app.notified) and CH_ID not in log.path_of("default").read_text()

    drive(open_ctx(), scenario)


def test_without_an_identifier_it_is_not_added(open_ctx, ch340):
    async def scenario(app, pilot):
        await add_ch340(app, pilot)
        await pilot.press(*"bench", "enter", "enter")
        await until(pilot, lambda: not app.busy and len(app.screen_stack) == 1)
        assert any("does not present itself" in m for m in app.notified) and "bench" not in inventory.load()

    drive(open_ctx(), scenario)


def test_read_id_asks_then_shows_what_it_gave_in_the_dialog_with_the_name_kept(open_ctx, ch340):
    async def scenario(app, pilot):
        await add_ch340(app, pilot)
        await pilot.press(*"bench")
        app.screen.query_one("#read", Button).press()
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert any("The board resets" in line for line in app.screen.details)
        await pilot.press("y")
        await until(pilot, lambda: not app.busy and isinstance(app.screen, AddBoardScreen))
        assert app.screen.said == [f"MAC: {CH_ID}"] and app.screen.query_one("#name", Input).value == "bench"
        await pilot.press(*CH_ID, "enter")  # the identifier has the focus
        await until(pilot, lambda: not app.busy and "bench" in inventory.load())
        assert CH_ID not in log.path_of("default").read_text()

    drive(open_ctx(), scenario)


def test_the_type_is_chosen_when_several_fit(open_ctx, ch340, home):
    other = CH_TYPES.replace('"ch340"', '"wroom"')
    (home / "work" / "familiar.toml").write_text(ROLES_PROJECT + CH_TYPES + other)

    async def scenario(app, pilot):
        await add_ch340(app, pilot)
        await pilot.press(*"bench", "enter", "down", "enter")  # the types: the second one
        await pilot.press(*CH_ID, "enter")
        await until(pilot, lambda: not app.busy and "bench" in inventory.load())
        assert inventory.load()["bench"].type == "wroom"

    drive(open_ctx(), scenario)


# --- linked devices and the ports of a board ---------------------------------------------------------------------------

def test_an_unknown_device_is_linked_with_a_board_in_its_details(open_ctx, lab):
    async def scenario(app, pilot):
        await open_board(app, pilot, "/dev/ttyUSB0")
        await pilot.click("#link")
        await until(pilot, lambda: isinstance(app.screen, LinkScreen))
        assert app.screen.names == ["desk", "old"]
        await pilot.press("enter", *"uart", "enter")  # desk
        await until(pilot, lambda: not app.busy and isinstance(app.screen, BoardScreen))
        assert app.screen.title_text == "board desk" and ("ports", "Ports") in app.screen.buttons
        assert inventory.load()["desk"].links == (inventory.Link("uart", "1a86", "7523"),)
        assert any("'uart' is linked with board 'desk' (port uart/00)" in m for m in app.notified)

    drive(open_ctx(), scenario)


async def open_part(app, pilot, text):
    """The item of Ports in the details of desk that starts with text."""
    await open_board(app, pilot, "desk")
    app.screen.query_one("#ports", Button).press()
    await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
    index = next(i for i, option in enumerate(app.screen.options) if option.startswith(text))
    await pilot.press(*["down"] * index, "enter")


def test_a_port_is_named_set_for_the_monitor_and_cleared(open_ctx, linked):
    async def scenario(app, pilot):
        async def change(*keys, button=None):
            await open_part(app, pilot, "port usb/00")
            await until(pilot, lambda: isinstance(app.screen, PortScreen))
            if button:
                app.screen.query_one(button, Button).press()
            await pilot.press(*keys)
            await until(pilot, lambda: not app.busy and isinstance(app.screen, BoardScreen))
            await pilot.press("escape")
            await pilot.pause()
            return inventory.load()["desk"]

        assert (await change("end", "2", "enter")).port_names == {"usb/00": "logs2"}
        assert (await change(button="#monitor")).monitor_port == "usb/00"
        board = await change(button="#clear")
        assert (board.monitor_port, board.port_names) == ("", {})

    drive(open_ctx(), scenario)


def test_unlink_asks_first(open_ctx, linked):
    async def scenario(app, pilot):
        for answer, links in (("n", 1), ("y", 0)):
            await open_part(app, pilot, "unlink usb")
            await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
            await pilot.press(answer)
            await until(pilot, lambda: not app.busy)
            await pilot.pause()
            assert len(inventory.load()["desk"].links) == links
            while len(app.screen_stack) > 1:
                await pilot.press("escape")
                await pilot.pause()

    drive(open_ctx(), scenario)


def test_add_board_in_the_details_of_an_unknown_board(open_ctx, lab):
    async def scenario(app, pilot):
        lab.append(ESP2)
        app.refresh_boards()
        screen = await open_board(app, pilot, "/dev/ttyACM1")
        assert screen.buttons == [("add", "Add board"), ("link", "Link with a board")]
        await pilot.click("#add")
        await until(pilot, lambda: isinstance(app.screen, AddBoardScreen))

    drive(open_ctx(), scenario)


def test_set_role_in_the_details_shows_the_roles_and_changes_it(open_ctx, lab):
    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#role")
        await until(pilot, lambda: isinstance(app.screen, RoleScreen))
        options = app.screen.query_one("OptionList")
        assert options.highlighted == 1  # nexus, the role it has now
        await pilot.press("up", "enter")  # (no role)
        await until(pilot, lambda: not app.busy and isinstance(app.screen, BoardScreen))
        assert "desk" not in profiles.roles("default")
        assert "board 'desk' has no role in profile default" in app.notified
        assert "role: -" in app.screen.lines

    drive(open_ctx(), scenario)


def test_extra_roles_are_chosen_in_the_details_from_the_roles_of_the_project(open_ctx, lab):
    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#extra")
        await until(pilot, lambda: isinstance(app.screen, ExtraRolesScreen))
        choices = app.screen.query_one(SelectionList)
        assert [str(choices.get_option_at_index(i).prompt) for i in range(choices.option_count)] == ["node"]
        choices.select("node")
        await pilot.click("#save")
        await until(pilot, lambda: not app.busy and isinstance(app.screen, BoardScreen))
        assert profiles.extra_roles("default") == {"desk": ["node"]}
        assert "board 'desk' is nexus in profile default, extra roles: node" in app.notified
        assert "extra roles: node" in app.screen.lines
        assert panel(app, "boards").rows()[0][1] == "nexus +node"
        await pilot.click("#extra")
        await until(pilot, lambda: isinstance(app.screen, ExtraRolesScreen))
        assert app.screen.query_one(SelectionList).selected == ["node"]
        app.screen.query_one(SelectionList).deselect("node")
        await pilot.click("#save")
        await until(pilot, lambda: not app.busy and isinstance(app.screen, BoardScreen))
        assert profiles.extra_roles("default") == {}

    drive(open_ctx(), scenario)


def test_a_board_without_a_role_has_no_extra_roles_button(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "old")
        assert ("extra", "Extra roles") not in screen.buttons

    drive(open_ctx(), scenario)


def test_no_role_for_a_board_with_extra_roles_is_refused(open_ctx, lab):
    profiles.set_extra_roles("default", "desk", ["node"])

    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#role")
        await until(pilot, lambda: isinstance(app.screen, RoleScreen))
        await pilot.press("up", "enter")  # (no role)
        await until(pilot, lambda: any("remove them first" in m for m in app.notified))
        assert profiles.roles("default") == {"desk": "nexus"}

    drive(open_ctx(), scenario)


def test_the_roles_of_the_boards_from_the_roles_menu(open_ctx, lab):
    profiles.set_role("default", "old", "node")
    profiles.set_extra_roles("default", "old", ["nexus"])

    async def scenario(app, pilot):
        await from_menu(app, pilot, "roles")
        await pilot.pause()
        assert isinstance(app.screen, InfoScreen) and app.screen.title_text == "roles of the boards in profile default"
        assert app.screen.lines == ["nexus: the hub", "from familiar.toml", "role of: desk", "extra role of: old",
                                    "node: -", "from familiar.toml", "role of: old"]

    drive(open_ctx(), scenario)


def test_a_new_role_from_set_role_is_defined_and_given(open_ctx, lab):
    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#role")
        await until(pilot, lambda: isinstance(app.screen, RoleScreen))
        await pilot.press("down", "down", "enter")  # from nexus: node, then + new role
        await until(pilot, lambda: isinstance(app.screen, RoleDefScreen))
        await pilot.press(*"probe", "tab", *"a probe", "enter")
        await until(pilot, lambda: not app.busy and isinstance(app.screen, BoardScreen))
        assert profiles.defined_roles("default") == {"probe": "a probe"}
        assert profiles.roles("default")["desk"] == "probe" and "role: probe" in app.screen.lines

    drive(open_ctx(), scenario)


def test_a_new_role_when_a_board_is_added(open_ctx, lab):
    async def scenario(app, pilot):
        await add_dialog(app, pilot, lab)
        await pilot.press(*"bench", "tab", "down", "down", "down", "enter")  # + new role
        await until(pilot, lambda: isinstance(app.screen, RoleDefScreen))
        await pilot.press(*"spare", "enter")
        await until(pilot, lambda: not app.busy and "bench" in inventory.load())
        assert profiles.defined_roles("default") == {"spare": ""} and profiles.roles("default")["bench"] == "spare"

    drive(open_ctx(), scenario)


def test_the_roles_menu_adds_a_role_changes_what_it_means_and_removes_it(open_ctx, lab):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "role_add")
        await until(pilot, lambda: isinstance(app.screen, RoleDefScreen))
        await pilot.press(*"spare", "tab", *"now and then", "enter")
        await until(pilot, lambda: not app.busy and "role 'spare' added in profile default" in app.notified)
        assert profiles.defined_roles("default") == {"spare": "now and then"}
        await from_menu(app, pilot, "role_help")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("enter")  # spare, the only role of the profile
        await until(pilot, lambda: isinstance(app.screen, RoleDefScreen))
        assert app.screen.query_one("#role-name").disabled
        app.screen.query_one("#role-help").value = "the second board"
        await pilot.click("#save")
        await until(pilot, lambda: not app.busy and "role 'spare': the second board" in app.notified)
        await from_menu(app, pilot, "role_remove")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.press("enter")
        await until(pilot, lambda: not app.busy and "role 'spare' removed from profile default" in app.notified)
        assert profiles.defined_roles("default") == {}

    drive(open_ctx(), scenario)


def test_only_the_roles_of_the_profile_change_in_the_roles_menu(open_ctx, lab):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "role_remove")  # none of the profile
        await pilot.pause()
        assert len(app.screen_stack) == 1 and any("no roles of your own" in m for m in app.notified)

    drive(open_ctx(), scenario)


# --- removing a board ---------------------------------------------------------------------------------------------------

def test_remove_in_the_details_asks_first_and_a_yes_removes_it_with_its_roles(open_ctx, lab):
    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#remove")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Remove board 'desk' from the collection, with its roles in every profile?"
        assert app.screen.focused.id == "no"
        await pilot.press("y")
        await until(pilot, lambda: not app.busy)
        await pilot.pause()
        assert "desk" not in inventory.load() and "desk" not in profiles.roles("default")
        assert "board 'desk' removed" in app.notified
        assert "desk" not in [r[0] for r in panel(app, "boards").rows()]

    drive(open_ctx(), scenario)


def test_delete_asks_too_and_no_keeps_the_board(open_ctx, lab):
    async def scenario(app, pilot):
        panel(app, "boards").query_one(DataTable).focus()
        await pilot.press("delete")  # desk is highlighted
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("enter")  # No has the focus
        await until(pilot, lambda: not app.busy)
        assert "desk" in inventory.load() and "board 'desk' was not removed" in app.notified

    drive(open_ctx(), scenario)


def test_delete_on_an_unknown_board_removes_nothing(open_ctx, lab):
    async def scenario(app, pilot):
        await highlight(app, pilot, "boards", "/dev/ttyUSB0")
        panel(app, "boards").query_one(DataTable).focus()  # Delete in the panel Commands is of the commands
        await pilot.press("delete")
        await pilot.pause()
        assert len(app.screen_stack) == 1 and "no board of your collection is highlighted" in app.notified

    drive(open_ctx(), scenario)
