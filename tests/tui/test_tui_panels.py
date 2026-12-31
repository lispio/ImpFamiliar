# SPDX-License-Identifier: Apache-2.0
"""The TUI: the panels (boards, commands, variants), the details of a board and its note, the history of the boards,
the sections of the Boards panel. Needs [tui]."""

import pytest

pytest.importorskip("textual")

from textual.widgets import Button, DataTable  # noqa: E402

from familiar.history import board_history  # noqa: E402
from familiar.boards import inventory, ports, usb  # noqa: E402
from familiar import actions  # noqa: E402
from familiar.config import profiles  # noqa: E402
from familiar.tui.dialogs.board import BoardScreen, NoteScreen, RenameScreen  # noqa: E402
from familiar.tui.info import InfoScreen  # noqa: E402
from familiar.tui.view import InfoView  # noqa: E402

from data import CH, ESP, ESP2, ESP_ID, ROLES_PROJECT, USB  # noqa: E402
from tui_helpers import drive, ended, from_menu, highlight, open_board, panel, shown_tab, until  # noqa: E402


# --- the panels: boards, commands, variants ------------------------------------------------------------------------

def test_the_panels_show_the_boards_the_commands_and_the_variants_of_the_first(open_ctx, lab):
    async def scenario(app, pilot):
        assert panel(app, "boards").rows() == [
            ["desk", "nexus", "ttyACM0", "", "", "esp32c6-usb"],
            ["unknown", "-", "ttyUSB0", "", "", "-"],
            ["old", "-", "-", "", "", "esp32c6-usb"]]
        assert [r[0] for r in panel(app, "commands").rows()] == ["build", "flash", "hello", "two", "say"]
        assert panel(app, "variants").border_title == "Variants of build"
        small, big = panel(app, "variants").rows()
        assert small[0] == "small" and small[1].startswith("built ") and small[1].endswith("1.0 MiB")
        assert big == ["big", "-", ""]

    drive(open_ctx(), scenario)


def test_the_commands_have_the_focus_at_the_start(open_ctx, lab):
    async def scenario(app, pilot):
        assert app.focused.parent is panel(app, "commands")
        assert panel(app, "commands").current() == "build"
        await pilot.press("down")
        await pilot.pause()
        assert panel(app, "commands").current() == "flash"

    drive(open_ctx(), scenario)


def test_a_command_highlighted_shows_its_variants(open_ctx, lab):
    async def scenario(app, pilot):
        commands = panel(app, "commands")
        commands.query_one(DataTable).focus()
        await pilot.press("down")  # flash: it needs image.bin, small only has it
        await pilot.pause()
        rows = panel(app, "variants").rows()
        assert [r[0] for r in rows] == ["small"] and rows[0][1].startswith("made ")
        await pilot.press("down")  # hello takes no variant
        await pilot.pause()
        assert panel(app, "variants").rows() == []
        assert panel(app, "variants").note == "command 'hello' takes no variant"

    drive(open_ctx(), scenario)


def test_without_a_project_the_commands_panel_says_why_and_the_boards_are_there(open_ctx, monkeypatch):
    monkeypatch.setattr(usb, "scan", lambda: [])

    async def scenario(app, pilot):
        assert panel(app, "boards").note == "no USB serial port connected"
        assert panel(app, "commands").rows() == [] and "no project configuration" in panel(app, "commands").note
        assert panel(app, "variants").rows() == []

    drive(open_ctx(), scenario)


def test_f5_reads_again_and_the_highlighted_command_stays(open_ctx, lab):
    async def scenario(app, pilot):
        panel(app, "commands").query_one(DataTable).focus()
        await pilot.press("down")
        lab.remove(CH)  # unplugged
        await pilot.press("f5")
        await pilot.pause()
        assert [r[:3] for r in panel(app, "boards").rows()] == [["desk", "nexus", "ttyACM0"], ["old", "-", "-"]]
        assert panel(app, "commands").current() == "flash"
        assert panel(app, "variants").border_title == "Variants of flash"

    drive(open_ctx(), scenario)


def test_view_refresh_in_the_menu_does_the_same(open_ctx, lab):
    async def scenario(app, pilot):
        lab.clear()
        await from_menu(app, pilot, "refresh")
        await pilot.pause()
        assert panel(app, "boards").note == "no USB serial port connected"

    drive(open_ctx(), scenario)


def test_a_board_in_use_is_busy_with_what_uses_it(open_ctx, lab, monkeypatch):
    monkeypatch.setattr(ports, "holders",
                        lambda device: [ports.Holder(123, "picocom", False)] if device == "/dev/ttyACM0" else [])

    async def scenario(app, pilot):
        assert [r[2] for r in panel(app, "boards").rows()] == ["ttyACM0  picocom", "ttyUSB0", "-"]

    drive(open_ctx(), scenario)


def test_a_board_with_several_ports_is_one_row_with_their_number(open_ctx, lab):
    lab[:] = [usb.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", f"0{n * 2}", "3-6.2")
              for n in range(3)]

    async def scenario(app, pilot):
        assert panel(app, "boards").rows()[0][0] == "▸ unknown (3)" and panel(app, "boards").rows()[1][0] == "  desk"
        assert app.connected == 1

    drive(open_ctx(), scenario)


def names(app):
    return [row[0] for row in panel(app, "boards").rows()]


def test_right_opens_a_board_with_its_ports_and_left_closes_it(open_ctx, linked):
    async def scenario(app, pilot):
        table = panel(app, "boards").query_one(DataTable)
        table.focus()
        assert names(app) == ["▸ desk (2)"]
        await pilot.press("right")
        assert names(app) == ["▾ desk (2)", "    00", "    usb/00 logs"]
        assert [r[2] for r in panel(app, "boards").rows()[1:]] == ["ttyACM0", "ttyACM3"]
        assert panel(app, "boards").headings() == ["── connected (1) ──"]  # the ports are not counted
        await pilot.press("down", "down")
        await pilot.pause()
        app.refresh_boards()
        assert panel(app, "boards").current() == "desk|usb/00"  # open, and the cursor where it was
        linked.remove(USB)
        app.refresh_boards()
        assert names(app) == ["▾ desk (1/2)", "    00", "    usb"]
        assert panel(app, "boards").rows()[2][2] == "not connected"
        assert panel(app, "boards").current() == "desk"  # the row of the port is gone
        await pilot.press("down", "left")
        assert names(app) == ["▸ desk (1/2)"] and panel(app, "boards").current() == "desk"

    drive(open_ctx(), scenario)


def test_a_click_on_the_arrow_opens_and_closes_and_one_on_the_name_does_not(open_ctx, linked):
    async def scenario(app, pilot):
        for x, rows in ((6, 1), (1, 3), (1, 1)):
            await pilot.click(panel(app, "boards").query_one(DataTable), offset=(x, 2))  # under the titles, a heading
            await pilot.pause()
            assert len(names(app)) == rows
            await pilot.pause(0.6)  # the next one is not a double click

    drive(open_ctx(), scenario)


def test_m_on_a_port_opens_that_port_and_the_other_keys_work_on_the_board(open_ctx, linked, board_writes):
    board_writes()

    async def scenario(app, pilot):
        boards_panel = panel(app, "boards")
        boards_panel.query_one(DataTable).focus()
        await pilot.press("right", "down", "down")
        await pilot.pause()
        await pilot.press("m")
        await until(pilot, lambda: shown_tab(app) is not None and shown_tab(app).lines())
        assert shown_tab(app).title_text == "monitor desk usb/00"
        assert "on /dev/ttyACM3" in shown_tab(app).lines()[0]
        await until(pilot, lambda: boards_panel.rows()[2][2] == "ttyACM3  monitor here")
        assert boards_panel.rows()[1][2] == "ttyACM0"  # the other port is free
        assert boards_panel.rows()[0][2] == "ttyACM0  usb/00: monitor here"
        boards_panel.query_one(DataTable).focus()
        await pilot.press("h")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "history of board desk"
        await pilot.press("escape")
        await pilot.pause()
        linked.remove(USB)
        app.refresh_boards()
        boards_panel.choose("desk|usb")
        await pilot.press("m")
        assert "this part of desk is not connected" in app.notified
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


def test_the_details_say_which_device_of_a_board_is_not_connected(open_ctx, linked):
    linked.remove(USB)

    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        assert "usb: not connected" in screen.lines
        assert any(line.startswith("port 00: /dev/ttyACM0") for line in screen.lines)

    drive(open_ctx(), scenario)


def test_a_board_without_a_serial_port_is_connected_with_no_port(open_ctx, lab, home, stlink):
    (home / "work" / "familiar.toml").write_text(ROLES_PROJECT + '''
[[types]]
name = "stm"
vid = "0483"
pid = "3748"
id = "usb-serial"
serial_port = false
''')
    stlink()
    inventory.save(inventory.load() | {"disco": inventory.Board("disco", "stm", "PROBE-1")})

    async def scenario(app, pilot):
        assert ["disco", "-", "no port", "", "", "stm"] in panel(app, "boards").rows()

    drive(open_ctx(), scenario)


def test_the_boards_are_read_again_by_themselves(open_ctx, lab):
    ctx = open_ctx()
    ctx.boards_refresh = 0.1  # [tui] boards_refresh takes whole seconds: shorter only here

    async def scenario(app, pilot):
        table = panel(app, "boards").query_one(DataTable)
        table.focus()
        await pilot.press("down")  # the unknown board
        lab.remove(ESP)  # desk unplugged: it moves to the end, not connected
        await until(pilot, lambda: [r[2] for r in panel(app, "boards").rows()] == ["ttyUSB0", "-", "-"])
        assert panel(app, "boards").current() == "/dev/ttyUSB0"  # the highlighted row is still the same board

    drive(ctx, scenario)


def test_the_same_boards_again_do_not_redraw_the_table(open_ctx, lab):
    async def scenario(app, pilot):
        table = panel(app, "boards").query_one(DataTable)
        table.focus()
        await pilot.press("down")
        cleared = []
        table.clear = lambda *a, **k: cleared.append(1)
        app.refresh_boards()
        assert cleared == [] and panel(app, "boards").current() == "/dev/ttyUSB0"

    drive(open_ctx(), scenario)


# --- the details of a board, its note -------------------------------------------------------------------------------

def test_a_long_note_is_cut_in_the_panel(open_ctx, lab):
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID, "the USB socket is loose, hold the cable")})

    async def scenario(app, pilot):
        assert panel(app, "boards").rows()[0][4] == "the USB socket is l…"  # 19 characters and …

    drive(open_ctx(), scenario)


def test_enter_on_a_board_shows_its_details_without_its_id(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        assert screen.title_text == "board desk" and screen.buttons == [
            ("role", "Set role"), ("extra", "Extra roles"), ("edit", "Edit note"), ("tools", "Tools"),
            ("rename", "Rename"), ("remove", "Remove"), ("command", "New command")]
        assert "tools: none: any command fits it" in screen.lines
        assert "role: nexus" in screen.lines
        assert "extra roles: -" in screen.lines
        assert "state: connected" in screen.lines and "USB: 303a:1001" in screen.lines
        assert "id: hidden: Show id (i) shows it here" in screen.lines
        assert not any(ESP_ID in line for line in screen.lines)
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_the_buttons_of_a_board_are_in_sight_in_a_small_terminal(open_ctx, lab):
    async def scenario(app, pilot):  # 80x24: what does not fit scrolls, the buttons stay
        screen = await open_board(app, pilot, "desk")
        await pilot.pause()
        assert all(button.region.bottom < app.size.height for button in screen.query(Button))
        assert screen.focused.id == "close"

    drive(open_ctx(), scenario)


def test_the_keys_are_in_tabs(open_ctx):
    async def scenario(app, pilot):
        await pilot.press("f1")
        await pilot.pause()
        assert [s.title for s in app.screen.sections] == ["General", "Run", "Boards", "Builds", "View", "Windows"]
        assert len(app.screen.query("TabPane")) == 6

    drive(open_ctx(), scenario)


def test_show_id_shows_it_in_this_window_only(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        await pilot.click("#show-id")
        await pilot.pause()
        assert f"id: {ESP_ID}" in screen.lines and not screen.query("#show-id")
        await pilot.press("escape")
        await pilot.pause()
        screen = await open_board(app, pilot, "desk")  # opened again: hidden again
        assert not any(ESP_ID in line for line in screen.lines)
        await pilot.press("i")
        await pilot.pause()
        assert f"id: {ESP_ID}" in screen.lines

    drive(open_ctx(), scenario)


def test_with_debug_the_details_show_the_id_and_no_button(open_ctx, lab):
    ctx = open_ctx()
    ctx.debug = True

    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        assert f"id: {ESP_ID}" in screen.lines and not screen.query("#show-id")

    drive(ctx, scenario)


def test_an_unknown_board_has_no_note_to_edit(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "/dev/ttyUSB0")
        assert screen.title_text == "board on /dev/ttyUSB0"
        assert screen.buttons == [("link", "Link with a board")]  # no type for it: it cannot be added
        assert not screen.query("#edit") and not screen.query("#show-id")  # no note, and no id to show
        assert "id: -" in screen.lines

    drive(open_ctx(), scenario)


async def edit_note(app, pilot, text):
    """Open desk, Edit note, put text in the field and press Enter; the details come back."""
    await open_board(app, pilot, "desk")
    await pilot.click("#edit")
    await until(pilot, lambda: isinstance(app.screen, NoteScreen))
    field = app.screen.query_one("Input")
    field.value = ""
    if text:
        await pilot.press(*text)  # typed letter by letter: the keys of the app (s, r, q, ...) must not fire
    await pilot.press("enter")
    await until(pilot, lambda: isinstance(app.screen, BoardScreen) and not app.busy)


def test_edit_note_saves_it_and_the_details_and_the_panel_show_it(open_ctx, lab):
    async def scenario(app, pilot):
        await edit_note(app, pilot, "loose")
        assert inventory.load()["desk"].note == "loose"
        assert "note: loose" in app.screen.lines
        assert panel(app, "boards").rows()[0][4] == "loose"
        assert "board 'desk' has a new note" in app.notified

    drive(open_ctx(), scenario)


def test_an_empty_note_takes_it_away_and_esc_changes_nothing(open_ctx, lab):
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID, "old note")})

    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#edit")
        await until(pilot, lambda: isinstance(app.screen, NoteScreen))
        assert app.screen.query_one("Input").value == "old note"
        await pilot.press("escape")
        await pilot.pause()
        assert inventory.load()["desk"].note == "old note" and len(app.screen_stack) == 1
        await edit_note(app, pilot, "")
        assert inventory.load()["desk"].note == "" and "board 'desk' has no note" in app.notified

    drive(open_ctx(), scenario)


async def rename(app, pilot, name, new):
    """Open the board name, Rename, put new in the field."""
    await open_board(app, pilot, name)
    await pilot.click("#rename")
    await until(pilot, lambda: isinstance(app.screen, RenameScreen))
    assert app.screen.query_one("Input").value == name
    app.screen.query_one("Input").value = new


def test_rename_takes_the_roles_along_and_the_board_stays_highlighted(open_ctx, lab):
    lab.insert(0, ESP2)
    inventory.save(dict(inventory.load(), first=inventory.Board("first", "esp32c6-usb", "AA:BB:CC:00:00:02")))
    profiles.set_extra_roles("default", "desk", ["node"])

    async def scenario(app, pilot):
        app.last_options["monitor", "desk"] = {"duration": "15m"}
        await rename(app, pilot, "desk", "bench")
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, BoardScreen) and not app.busy)
        assert app.screen.title_text == "board bench"
        assert "board 'desk' is now 'bench' (its roles in every profile too)" in app.notified
        assert set(inventory.load()) == {"bench", "old", "first"}
        assert profiles.roles("default") == {"bench": "nexus"}
        assert profiles.extra_roles("default") == {"bench": ["node"]}
        assert app.last_options == {("monitor", "bench"): {"duration": "15m"}}
        await pilot.press("escape")
        await pilot.pause()
        assert panel(app, "boards").current() == "bench"  # not the first one of the list

    drive(open_ctx(), scenario)


@pytest.mark.parametrize("new, said", [("old", "board 'old' is in the collection already"),
                                       ("my desk", "invalid board name 'my desk'")])
def test_rename_to_a_taken_or_a_wrong_name_is_told_and_changes_nothing(open_ctx, lab, new, said):
    async def scenario(app, pilot):
        await rename(app, pilot, "desk", new)
        await pilot.click("#save")
        await until(pilot, lambda: any(said in m for m in app.notified) and not app.busy)
        assert set(inventory.load()) == {"desk", "old"} and profiles.roles("default") == {"desk": "nexus"}

    drive(open_ctx(), scenario)


def test_rename_with_esc_or_the_same_name_changes_nothing(open_ctx, lab):
    async def scenario(app, pilot):
        for key, text in (("escape", "bench"), ("enter", "desk"), ("enter", "")):
            await rename(app, pilot, "desk", text)
            await pilot.press(key)
            await pilot.pause()
            assert len(app.screen_stack) == 1 and not app.busy and app.notified == []
        assert set(inventory.load()) == {"desk", "old"}

    drive(open_ctx(), scenario)


def test_the_buttons_of_the_details_are_in_two_rows_and_fit_in_80_columns(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        rows = [[button.id for button in row.query("Button")] for row in screen.query(".buttons")]
        assert rows == [["role", "extra", "edit", "rename", "remove"], ["show-id", "history", "tools", "command", "close"]]
        box = screen.query_one("Vertical").content_region
        assert all(box.contains_region(button.region) for button in screen.query("Button"))
        for button in screen.query("Button"):  # a frame that is not in the colour of the background
            edge, colour = button.styles.border_top
            assert edge == "round" and colour != screen.query_one("Vertical").styles.background

    drive(open_ctx(), scenario)


# --- the history of the boards: h, History, the menu Boards ----------------------------------------------------------

@pytest.fixture
def past(lab):
    """desk was used in this project (work) and in another one."""
    board_history.add("run", "desk", command="flash", variant="nexus", profile="lab", project="Imp [x] Lab",
                      result="failed")
    board_history.add("run", "desk", command="flash", variant="small", profile="default", project="work", result="ok")


def test_the_last_run_is_in_the_panel_and_in_the_details(open_ctx, past):
    async def scenario(app, pilot):
        assert panel(app, "boards").rows()[0][3].startswith("flash small, ")
        screen = await open_board(app, pilot, "desk")
        assert any(line.startswith("last run: flash small, ") for line in screen.lines)
        await pilot.press("h")
        await until(pilot, lambda: app.screen is not screen)
        assert app.screen.title_text == "history of board desk"
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen is screen  # back in the details
        await pilot.click("#history")
        await until(pilot, lambda: app.screen is not screen)

    drive(open_ctx(), scenario)


def test_h_shows_the_history_in_this_project_and_the_full_one(open_ctx, past):
    async def scenario(app, pilot):
        await highlight(app, pilot, "boards", "desk")
        await pilot.press("h")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        own, full = app.screen.sections
        assert (own.title, full.title) == ("work", "Full history")
        assert [(r.value, r.hint, r.kind) for r in own.rows] == [("flash small: ok", "profile default", "ok")]
        assert [(r.value, r.hint, r.kind) for r in full.rows] == [
            ("flash small: ok", "work, profile default", "ok"),
            ("flash nexus: failed", "Imp [x] Lab, profile lab", "problem")]

    drive(open_ctx(), scenario)


def test_the_history_opens_in_a_tab_but_from_the_window_of_a_board_in_a_window(open_ctx, past):
    actions.act_config.set_view_in_tab(open_ctx(), "history", True, ())

    async def scenario(app, pilot):
        await from_menu(app, pilot, "history")
        await until(pilot, lambda: isinstance(app.tab.view, InfoView))
        assert app.tab.name == "history" and len(app.screen_stack) == 1
        assert [section.title for section in app.tab.view.sections] == ["work", "Full history", "Pipelines"]
        assert any(line.endswith(": desk  flash small: ok") for line in app.tab.view.lines)
        await pilot.press("escape")  # Esc closes it, and its tab
        await until(pilot, lambda: len(app.tabs) == 1)
        screen = await open_board(app, pilot, "desk")
        await pilot.press("h")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen) and app.screen is not screen)
        assert app.screen.title_text == "history of board desk" and app.screen.query_one("#in-tab").value
        assert len(app.tabs) == 1

    drive(open_ctx(), scenario)


def test_the_history_of_all_the_boards_is_in_the_menu_view(open_ctx, past):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "history")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "history"
        assert [section.title for section in app.screen.sections] == ["work", "Full history", "Pipelines"]
        assert app.screen.sections[0].rows[0].value == "desk  flash small: ok"

    drive(open_ctx(), scenario)


def test_without_a_history_the_window_says_so_and_an_unknown_board_has_none(open_ctx, lab):
    async def scenario(app, pilot):
        await highlight(app, pilot, "boards", "desk")
        await pilot.press("h")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.lines == ["nothing in this project yet", "nothing yet"]
        await pilot.press("escape")
        await pilot.pause()
        await highlight(app, pilot, "boards", "/dev/ttyUSB0")
        await pilot.press("h")
        await pilot.pause()
        assert "only a board of your collection has a history" in app.notified and len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


# --- the sections of the Boards panel ---------------------------------------------------------------------------------

def test_the_boards_are_in_sections_shown_only_with_boards_in_them(open_ctx, lab, monkeypatch):
    lab.append(ESP2)
    monkeypatch.setattr(ports, "holders",
                        lambda device: [ports.Holder(1, "picocom", False)] if device == "/dev/ttyACM0" else [])

    async def scenario(app, pilot):
        boards_panel = panel(app, "boards")
        assert boards_panel.headings() == ["── busy (1) ──", "── unknown (2) ──", "── not connected (1) ──"]
        assert [r[0] for r in boards_panel.rows()] == ["desk", "unknown", "unknown", "old"]
        assert boards_panel.current() == "desk"  # the cursor is never on a heading
        lab.remove(CH)
        lab.remove(ESP2)
        monkeypatch.setattr(ports, "holders", lambda device: [])
        app.refresh_boards()
        await pilot.pause()
        assert boards_panel.headings() == ["── connected (1) ──", "── not connected (1) ──"]

    drive(open_ctx(), scenario)


def test_up_and_down_go_over_the_headings(open_ctx, lab):
    async def scenario(app, pilot):
        boards_panel = panel(app, "boards")
        boards_panel.query_one(DataTable).focus()
        seen = []
        for _ in range(3):  # desk, the unknown one, old: two headings between them
            seen.append(boards_panel.current())
            await pilot.press("down")
            await pilot.pause()
        seen.append(boards_panel.current())
        assert seen == ["desk", "/dev/ttyUSB0", "old", "old"]  # at the end it stays
        await pilot.press("up")
        await pilot.pause()
        assert boards_panel.current() == "/dev/ttyUSB0"
        await pilot.press("up")
        await pilot.pause()
        assert boards_panel.current() == "desk"
        await pilot.press("up")  # the first heading is above: it stays on desk
        await pilot.pause()
        assert boards_panel.current() == "desk"

    drive(open_ctx(), scenario)


def test_a_board_that_becomes_busy_moves_to_its_section_and_the_cursor_follows(open_ctx, runs, board_writes):
    board_writes()

    async def scenario(app, pilot):
        boards_panel = panel(app, "boards")
        assert boards_panel.headings()[0] == "── connected (1) ──"
        await pilot.press("m")
        await until(pilot, lambda: boards_panel.headings()[0] == "── busy (1) ──")
        assert boards_panel.current() == "desk"
        await pilot.press("s")
        await ended(pilot, app)
        assert boards_panel.headings()[0] == "── connected (1) ──" and boards_panel.current() == "desk"

    drive(open_ctx(), scenario)
