# SPDX-License-Identifier: Apache-2.0
"""The TUI, driven as a person would: keys and clicks (Textual's run_test, no real terminal). Needs [tui]."""

import asyncio
import dataclasses
import threading
import time

import pytest

pytest.importorskip("textual")

import serial  # noqa: E402

from familiar import __version__, actions, boards, history, log, ports, profiles, trust  # noqa: E402
from familiar import monitor as serial_monitor  # noqa: E402
from familiar.errors import UsageError  # noqa: E402
from familiar.tui.app import FamiliarApp  # noqa: E402
from familiar.tui.dialogs import OptionsScreen, OutputsScreen, ProfileScreen, TabNameScreen  # noqa: E402
from familiar.tui.paths import PathsScreen, PathScreen  # noqa: E402
from familiar.tui.info import InfoScreen, Row, Section, tilde  # noqa: E402
from familiar.tui.library import LibraryScreen  # noqa: E402
from familiar.tui.menu import MENUS, MenuScreen  # noqa: E402
from familiar.tui.new_command import FLASH_STOPS, CommandScreen  # noqa: E402
from familiar.tui.new_pipeline import PipelineScreen, StepScreen, WhatScreen  # noqa: E402
from familiar.tui.output import Tile  # noqa: E402
from familiar.tui.tabs import TILE_LINES  # noqa: E402
from familiar.tui.project import NewProjectScreen, ProjectScreen  # noqa: E402
from familiar.tui.panels import Panel, script_rows  # noqa: E402
from textual.widgets import (Button, DataTable, Input, OptionList, RadioButton, SelectionList, Static,  # noqa: E402
                             TabbedContent, TextArea)
from familiar.tui.board import (AddBoardScreen, BoardScreen, ExtraRolesScreen, LinkScreen, NoteScreen,  # noqa: E402
                                PortScreen, RenameScreen, RoleDefScreen, RoleScreen)
from familiar.tui.ui import ChooseScreen, ConfirmScreen, TuiUi  # noqa: E402
from test_actions import CH, ESP, ESP_ID, RUN_PROJECT  # noqa: E402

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


def ask_in_worker(app, question, name="test"):
    """Ask question(ui) in a worker thread, as the action name does; its answer (or the error) lands in the list."""
    answers, ui = [], TuiUi(app, name)

    def job():
        try:
            answers.append(question(ui))
        except UsageError as e:
            answers.append(e)

    app.run_worker(job, thread=True)
    return answers


async def from_menu(app, pilot, action):
    """Choose the item of the menu that does action, with the keys."""
    title, item = next((i, j) for i, (_, items) in enumerate(MENUS) if not isinstance(items, str)
                       for j, (name, _) in enumerate(items) if name == action)
    await pilot.press("f2")
    await until(pilot, lambda: isinstance(app.screen, MenuScreen))
    await pilot.press(*["down"] * title, "right", *["down"] * item, "enter")


def state(app):
    """The parts of the state shown in the top bar."""
    parts = [app.query_one(f"#bar-{name}") for name in ("profile", "project", "boards", "running")]
    return [str(p.label if isinstance(p, Button) else p.content).removeprefix("│ ") for p in parts if p.display]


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


# --- the panels: boards, commands, variants ------------------------------------------------------------------------

@pytest.fixture
def lab(monkeypatch, home):
    """The project of the run tests; desk (role nexus) and an unknown board connected, old not; small is built. The list
    is what is connected: a test adds to it and takes from it, as a person plugs and unplugs."""
    (home / "work" / "familiar.toml").write_text(ROLES_PROJECT)
    found = [ESP, CH]
    monkeypatch.setattr(boards, "scan", lambda: list(found))
    monkeypatch.setattr(ports, "holders", lambda device: [])
    boards.save({"desk": boards.Board("desk", "esp32c6-usb", ESP_ID),
                 "old": boards.Board("old", "esp32c6-usb", "AA:BB:CC:00:00:09")})
    profiles.ensure_default()
    profiles.set_role("default", "desk", "nexus")
    (home / "work" / "build" / "small").mkdir(parents=True)
    (home / "work" / "build" / "small" / "image.bin").write_bytes(b"x" * 2**20)
    return found


ROLES_PROJECT = RUN_PROJECT.replace('name = "nexus"\n', 'name = "nexus"\nhelp = "the hub"\n')
assert ROLES_PROJECT != RUN_PROJECT


def panel(app, name):
    return app.query_one(f"#{name}", Panel)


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
    monkeypatch.setattr(boards, "scan", lambda: [])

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
    lab[:] = [boards.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", f"0{n * 2}", "3-6.2")
              for n in range(3)]

    async def scenario(app, pilot):
        assert panel(app, "boards").rows()[0][0] == "▸ unknown (3)" and panel(app, "boards").rows()[1][0] == "  desk"
        assert app.connected == 1

    drive(open_ctx(), scenario)


# desk with two USB devices: its own one (ESP) and a linked one, as the two cables of an ESP32-S3.
USB = boards.Port("/dev/ttyACM3", "303a", "4001", "USB-1", "Espressif", "00", "3-2")


@pytest.fixture
def linked(lab):
    """desk with a linked device, both connected; the cursor is on the table."""
    boards.save({"desk": boards.Board("desk", "esp32c6-usb", ESP_ID, port_names={"usb/00": "logs"},
                                      links=(boards.Link("usb", "303a", "4001", "USB-1"),))})
    lab[:] = [dataclasses.replace(ESP, interface="00"), USB]
    return lab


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
    boards.save(boards.load() | {"disco": boards.Board("disco", "stm", "PROBE-1")})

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


# --- runs: r, d, s, x and the tabs ----------------------------------------------------------------------------------

RUNS = ROLES_PROJECT + '''
[[commands]]
name = "talk"
run = ["sh", "-c", "echo one; echo two"]

[[commands]]
name = "bad"
run = ["false"]

[[commands]]
name = "long"
run = ["sleep", "30"]
'''


@pytest.fixture
def runs(lab, home):
    """The project of lab with commands that write, fail and last, trusted already; desk is highlighted first."""
    path = home / "work" / "familiar.toml"
    path.write_text(RUNS)
    trust.trust("default", path)
    return home / "work"


async def highlight(app, pilot, name, key):
    """Move the cursor of a panel to the row key, as Up and Down would."""
    found = panel(app, name)
    found.query_one(DataTable).move_cursor(row=[k for k, _ in found.shown].index(key))
    await pilot.pause()


def shown_tab(app):
    """The Output of the tile chosen, or None."""
    return app.selected


def runs_now(app):
    """The tile chosen is of an action that runs."""
    return app.selected is not None and app.selected.state == "running"


async def ended(pilot, app):
    """The Output chosen, once its run has ended and nothing runs any more."""
    await until(pilot, lambda: shown_tab(app) is not None and shown_tab(app).state != "running" and not app.busy)
    await pilot.pause()
    return shown_tab(app)


def test_d_shows_what_would_run_in_a_new_tab_and_runs_nothing(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "flash")
        await pilot.press("d")
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: flash small · desk (role nexus)" and tab.state == "ok"
        lines = tab.lines()
        assert lines[0].startswith("in ") and lines[0].endswith("(board: desk (role nexus)):")
        assert "/dev/ttyACM0" in lines[1]
        assert not (runs / "flashed.txt").exists()

    drive(open_ctx(), scenario)


ARGS = RUNS.replace('name = "say"\nargs = true\n', 'name = "say"\nargs = true\ndefault_args = ["dflt"]\n')
assert ARGS != RUNS


async def options(app, pilot, key, panel_name, row, **fields):
    """key (R or o) on the row of a panel, and the fields of the dialog set: args, file, duration (text), save,
    reset (True or False)."""
    await highlight(app, pilot, panel_name, row)
    await pilot.press(key)
    await until(pilot, lambda: isinstance(app.screen, OptionsScreen))
    for name, value in fields.items():
        widget = app.screen.query_one(f"#{name}")
        widget.value = value
    await pilot.pause()
    return app.screen


def saved(home):
    """The files saved in the data folder of profile default."""
    folder = home / "data" / "familiar" / "default"
    return sorted(folder.iterdir()) if folder.is_dir() else []


def test_big_r_runs_the_command_with_the_arguments_typed(open_ctx, runs):
    (runs / "familiar.toml").write_text(ARGS)
    trust.trust("default", runs / "familiar.toml")

    async def scenario(app, pilot):
        await options(app, pilot, "R", "commands", "say", args="'a  b' c")
        await pilot.press("enter")
        tab = await ended(pilot, app)
        assert tab.title_text == "say -- 'a  b' c"
        assert tab.state == "ok" and tab.lines() == ["a  b c", "familiar: say: done"]

    drive(open_ctx(), scenario)


def test_big_r_dry_run_shows_the_arguments_and_empty_is_none_not_default_args(open_ctx, runs):
    (runs / "familiar.toml").write_text(ARGS)
    trust.trust("default", runs / "familiar.toml")

    async def scenario(app, pilot):
        await options(app, pilot, "R", "commands", "say", args="-s one")
        await pilot.click("#dry")
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: say -- -s one" and tab.lines()[1] == "  echo -s one"
        await options(app, pilot, "R", "commands", "say", args="")
        await pilot.click("#dry")
        await until(pilot, lambda: shown_tab(app) is not tab)
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: say --" and tab.lines()[1] == "  echo"

    drive(open_ctx(), scenario)


def test_big_r_has_the_options_of_the_last_time_of_the_command(open_ctx, runs):
    async def scenario(app, pilot):
        await options(app, pilot, "R", "commands", "say", args="--only-failed", duration="15m")
        await pilot.click("#dry")
        await ended(pilot, app)
        screen = await options(app, pilot, "R", "commands", "say")
        assert screen.query_one("#args", Input).value == "--only-failed"
        assert screen.query_one("#duration", Input).value == "15m"
        await pilot.press("escape")
        screen = await options(app, pilot, "R", "commands", "talk")
        assert screen.query_one("#duration", Input).value == ""  # another command: its own
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_big_r_with_an_unclosed_quote_or_a_wrong_time_says_so_and_the_dialog_stays(open_ctx, runs):
    async def scenario(app, pilot):
        screen = await options(app, pilot, "R", "commands", "say", args="'a b")
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen is screen
        assert "No closing quotation" in str(screen.query_one("#error", Static).render())
        screen.query_one("#args", Input).value = "a"
        screen.query_one("#duration", Input).value = "2 hours"
        await pilot.click("#run")
        await pilot.pause()
        assert app.screen is screen
        assert "invalid duration '2 hours'" in str(screen.query_one("#error", Static).render())
        assert shown_tab(app) is None

    drive(open_ctx(), scenario)


def test_big_r_on_a_command_without_args_has_no_arguments_but_saves(open_ctx, runs, home):
    async def scenario(app, pilot):
        screen = await options(app, pilot, "R", "commands", "talk", save=True)
        assert screen.query_one("#args", Input).disabled
        assert screen.query_one("#file", Input).placeholder.endswith("/familiar/default/")
        assert not screen.query_one("#file", Input).disabled
        await pilot.click("#run")
        tab = await ended(pilot, app)
        assert tab.title_text == "talk" and tab.state == "ok"
        assert any(line.startswith("familiar: saving the output to ") for line in tab.lines())
        files = saved(home)
        assert [f.name.startswith("talk-") for f in files] == [True]
        text = files[0].read_text()
        assert "one" in text and "two" in text

    drive(open_ctx(), scenario)


def test_big_r_saves_to_the_file_given_and_never_over_one_that_exists(open_ctx, runs):
    async def scenario(app, pilot):
        await options(app, pilot, "R", "commands", "talk", save=True, file=str(runs / "talk.log"))
        await pilot.click("#run")
        tab = await ended(pilot, app)
        assert tab.state == "ok" and "two" in (runs / "talk.log").read_text()
        await options(app, pilot, "R", "commands", "talk")  # the same file, from the last time
        await pilot.click("#run")
        await until(pilot, lambda: shown_tab(app) is not tab)
        tab = await ended(pilot, app)
        assert tab.state == "error" and "the file exists already; give another name" in tab.lines()[-1]

    drive(open_ctx(), scenario)


def test_big_r_with_a_time_stops_the_run_after_it(open_ctx, runs):
    async def scenario(app, pilot):
        await options(app, pilot, "R", "commands", "long", duration="1s")
        await pilot.click("#run")
        tab = await ended(pilot, app)
        assert tab.state == "stopped" and tab.lines()[-1] == "familiar: long: stopped after 1s (--duration)"

    drive(open_ctx(), scenario)


def test_r_runs_the_command_and_its_tab_shows_the_output_and_the_end(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "talk")
        await pilot.press("r")
        tab = await ended(pilot, app)
        assert tab.state == "ok" and tab.lines() == ["one", "two", "familiar: talk: done"]
        assert str(app.query_one(Tile).border_title) == "✓ talk"

    drive(open_ctx(), scenario)


def test_a_failed_run_says_so_in_its_tab_and_in_a_notification(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "bad")
        await pilot.press("r")
        tab = await ended(pilot, app)
        assert tab.state == "failed" and tab.lines() == ["familiar: bad: failed with exit code 1"]
        assert "bad: failed with exit code 1" in app.notified

    drive(open_ctx(), scenario)


def test_s_stops_a_run_and_it_is_told_with_s(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        await pilot.press("s")
        tab = await ended(pilot, app)
        assert tab.state == "interrupted" and tab.lines() == ["familiar: long: stopped (s)"]

    drive(open_ctx(), scenario)


def test_flash_asks_first_on_the_highlighted_board_and_a_yes_runs_it(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "flash")
        await pilot.press("r")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "flash small on desk (role nexus)?"
        assert app.screen.details == ["familiar: desk (role nexus): The board restarts."]
        await pilot.press("y")
        tab = await ended(pilot, app)
        assert tab.state == "ok" and (runs / "flashed.txt").read_text() == "flashed /dev/ttyACM0\n"

    drive(open_ctx(), scenario)


def test_a_no_to_flash_runs_nothing_and_the_tab_says_why(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "flash")
        await pilot.press("r")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("escape")
        tab = await ended(pilot, app)
        assert tab.state == "error" and tab.lines() == ["familiar: nothing was done"]
        assert not (runs / "flashed.txt").exists()

    drive(open_ctx(), scenario)


def test_the_board_comes_from_the_boards_panel(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "boards", "old")  # in the collection, not connected
        await highlight(app, pilot, "commands", "flash")
        await pilot.press("d")
        await until(pilot, lambda: not app.busy)
        await pilot.pause()
        assert shown_tab(app) is None and any("old" in m for m in app.notified)

    drive(open_ctx(), scenario)


def test_q_while_a_run_goes_on_asks_and_no_keeps_it(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        await pilot.press("q")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "run long is running. Stop it and quit?"
        await pilot.press("n")
        await pilot.pause()
        assert app.return_code is None and app.busy == "run long"
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


def test_x_closes_a_tab_that_ended_but_not_one_that_runs(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        await pilot.press("x")
        await pilot.pause()
        assert shown_tab(app) is not None and any("stop it first (s)" in m for m in app.notified)
        await pilot.press("s")
        await ended(pilot, app)
        await pilot.press("x")
        await pilot.pause()
        assert shown_tab(app) is None and not app.query_one("#outputs").display

    drive(open_ctx(), scenario)


# --- the details of a board, its note -------------------------------------------------------------------------------

async def open_board(app, pilot, key):
    await highlight(app, pilot, "boards", key)
    panel(app, "boards").query_one(DataTable).focus()
    await pilot.press("enter")
    await until(pilot, lambda: isinstance(app.screen, BoardScreen))
    return app.screen


def test_a_long_note_is_cut_in_the_panel(open_ctx, lab):
    boards.save({"desk": boards.Board("desk", "esp32c6-usb", ESP_ID, "the USB socket is loose, hold the cable")})

    async def scenario(app, pilot):
        assert panel(app, "boards").rows()[0][4] == "the USB socket is l…"  # 19 characters and …

    drive(open_ctx(), scenario)


def test_enter_on_a_board_shows_its_details_without_its_id(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        assert screen.title_text == "board desk" and screen.buttons == [
            ("role", "Set role"), ("extra", "Extra roles"), ("edit", "Edit note"), ("rename", "Rename"),
            ("remove", "Remove"), ("command", "New command")]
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
        assert [s.title for s in app.screen.sections] == ["General", "Run", "Boards", "View", "Windows"]
        assert len(app.screen.query("TabPane")) == 5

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
        assert boards.load()["desk"].note == "loose"
        assert "note: loose" in app.screen.lines
        assert panel(app, "boards").rows()[0][4] == "loose"
        assert "board 'desk' has a new note" in app.notified

    drive(open_ctx(), scenario)


def test_an_empty_note_takes_it_away_and_esc_changes_nothing(open_ctx, lab):
    boards.save({"desk": boards.Board("desk", "esp32c6-usb", ESP_ID, "old note")})

    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await pilot.click("#edit")
        await until(pilot, lambda: isinstance(app.screen, NoteScreen))
        assert app.screen.query_one("Input").value == "old note"
        await pilot.press("escape")
        await pilot.pause()
        assert boards.load()["desk"].note == "old note" and len(app.screen_stack) == 1
        await edit_note(app, pilot, "")
        assert boards.load()["desk"].note == "" and "board 'desk' has no note" in app.notified

    drive(open_ctx(), scenario)


async def rename(app, pilot, name, new):
    """Open the board name, Rename, put new in the field."""
    await open_board(app, pilot, name)
    await pilot.click("#rename")
    await until(pilot, lambda: isinstance(app.screen, RenameScreen))
    assert app.screen.query_one("Input").value == name
    app.screen.query_one("Input").value = new


def test_rename_takes_the_roles_along_and_the_board_stays_highlighted(open_ctx, lab):
    lab.insert(0, boards.Port("/dev/ttyACM1", "303a", "1001", "AA:BB:CC:00:00:02", "Espressif"))
    boards.save(dict(boards.load(), first=boards.Board("first", "esp32c6-usb", "AA:BB:CC:00:00:02")))
    profiles.set_extra_roles("default", "desk", ["node"])

    async def scenario(app, pilot):
        app.last_options["monitor", "desk"] = {"duration": "15m"}
        await rename(app, pilot, "desk", "bench")
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, BoardScreen) and not app.busy)
        assert app.screen.title_text == "board bench"
        assert "board 'desk' is now 'bench' (its roles in every profile too)" in app.notified
        assert set(boards.load()) == {"bench", "old", "first"}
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
        assert set(boards.load()) == {"desk", "old"} and profiles.roles("default") == {"desk": "nexus"}

    drive(open_ctx(), scenario)


def test_rename_with_esc_or_the_same_name_changes_nothing(open_ctx, lab):
    async def scenario(app, pilot):
        for key, text in (("escape", "bench"), ("enter", "desk"), ("enter", "")):
            await rename(app, pilot, "desk", text)
            await pilot.press(key)
            await pilot.pause()
            assert len(app.screen_stack) == 1 and not app.busy and app.notified == []
        assert set(boards.load()) == {"desk", "old"}

    drive(open_ctx(), scenario)


def test_the_buttons_of_the_details_are_in_two_rows_and_fit_in_80_columns(open_ctx, lab):
    async def scenario(app, pilot):
        screen = await open_board(app, pilot, "desk")
        rows = [[button.id for button in row.query("Button")] for row in screen.query(".buttons")]
        assert rows == [["role", "extra", "edit", "rename", "remove"], ["show-id", "history", "command", "close"]]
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
    history.add("run", "desk", command="flash", variant="nexus", profile="lab", project="Imp [x] Lab", result="failed")
    history.add("run", "desk", command="flash", variant="small", profile="default", project="work", result="ok")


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


# --- the monitor: m, M ------------------------------------------------------------------------------------------------

class FakeSerial:
    """A port in place of a real one: read gives the pieces, then nothing."""

    def __init__(self, pieces):
        self.pieces, self.closed = list(pieces), False

    def read(self, size):
        if self.pieces:
            return self.pieces.pop(0)
        time.sleep(0.02)
        return b""

    def close(self):
        self.closed = True


@pytest.fixture
def board_writes(monkeypatch, lab):
    """board_writes(*pieces): what desk writes to the monitor; the fake port is returned."""
    def make(*pieces):
        port = FakeSerial(pieces)
        monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: port)
        return port
    return make


def test_m_shows_what_the_board_writes_in_whole_lines_and_the_board_is_busy(open_ctx, runs, board_writes):
    z = "ż".encode()  # two bytes: the pieces cut it in two, and a line too
    port = board_writes(b"Hello Wo", b"rld! za" + z[:1], z[1:] + "ółć\r\nse".encode(), b"cond\r\n")

    async def scenario(app, pilot):
        await pilot.press("m")  # desk is highlighted
        await until(pilot, lambda: shown_tab(app) is not None and len(shown_tab(app).lines()) >= 3)
        assert shown_tab(app).title_text == "monitor desk"
        assert shown_tab(app).lines() == [
            "familiar: monitor of desk (role nexus) on /dev/ttyACM0, 115200 baud; s ends it",
            "Hello World! zażółć", "second"]
        assert panel(app, "boards").rows()[0][2] == "ttyACM0  monitor here"
        await pilot.press("s")
        tab = await ended(pilot, app)
        assert tab.state == "interrupted" and tab.lines()[-1] == "familiar: monitor ended (s)"
        assert port.closed and panel(app, "boards").rows()[0][2] == "ttyACM0"

    drive(open_ctx(), scenario)


def test_another_action_runs_while_the_monitor_does_but_not_the_same_one_twice(open_ctx, runs, board_writes):
    board_writes()

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: runs_now(app))
        monitor = app.selected
        await pilot.press("m")
        assert "monitor desk is running: wait until it ends" in app.notified
        await highlight(app, pilot, "commands", "talk")
        await pilot.press("r")
        await until(pilot, lambda: app.selected is not monitor and app.selected.state == "ok")
        assert app.selected.lines() == ["one", "two", "familiar: talk: done"] and monitor.state == "running"
        app.select_output(monitor)
        await pilot.press("s")
        await ended(pilot, app)
        assert monitor.state == "interrupted"

    drive(open_ctx(), scenario)


async def flash_desk(app, pilot, command="flash"):
    """Run command on desk, whose monitor is on: the question about it is open."""
    await highlight(app, pilot, "commands", command)
    await pilot.press("r")
    await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))


def test_flash_on_a_board_with_its_monitor_warns_no_keeps_it_yes_makes_it_wait(open_ctx, runs, board_writes):
    board_writes()

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: panel(app, "boards").rows()[0][2] == "ttyACM0  monitor here")
        monitor = app.selected
        await flash_desk(app, pilot)
        assert app.screen.source == "run flash small on desk"
        assert ("familiar: desk (role nexus): The port is used here by monitor desk: it will wait, and go on when "
                "this ends.") in app.screen.details
        await pilot.press("n")
        await until(pilot, lambda: app.busy == "monitor desk")
        assert app.selected.state == "error" and monitor.state == "running"
        assert not (runs / "flashed.txt").exists() and not any("is given to" in line for line in monitor.lines())
        await pilot.press("r")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: any("is connected again on /dev/ttyACM0" in line for line in monitor.lines()))
        assert app.selected.state == "ok" and (runs / "flashed.txt").read_text() == "flashed /dev/ttyACM0\n"
        assert ("familiar: monitor: desk (role nexus): the port is given to run flash small on desk; the monitor goes "
                "on when that ends (s ends it)") in monitor.lines()
        assert monitor.state == "running" and app.port_users("/dev/ttyACM0", None) == [("monitor desk", True)]
        app.select_output(monitor)
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


def test_the_monitor_waits_as_long_as_the_flash_works_and_s_ends_it_meanwhile(open_ctx, runs, board_writes):
    (runs / "familiar.toml").write_text(RUNS + '\n[[commands]]\nname = "slow-flash"\nboard = true\n'
                                        'run = ["sleep", "30"]\n')
    trust.trust("default", runs / "familiar.toml")
    board_writes()

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: runs_now(app))
        monitor = app.selected
        await flash_desk(app, pilot, "slow-flash")
        await pilot.press("y")
        await until(pilot, lambda: monitor.state == "waiting")
        flash = app.selected
        await pilot.pause(0.5)  # it looks for its board several times meanwhile
        assert monitor.state == "waiting" and flash.state == "running"
        await pilot.press("s")  # a flash that does not end well: the monitor is back too
        await until(pilot, lambda: flash.state == "interrupted" and monitor.state == "running")
        await pilot.press("r")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: monitor.state == "waiting")
        app.select_output(monitor)
        await pilot.press("s")
        await until(pilot, lambda: monitor.state == "interrupted")
        assert "monitor" not in app.busy  # only the flash goes on
        app.running[0].stop.set()
        await until(pilot, lambda: not app.busy)

    drive(open_ctx(), scenario)


def test_two_monitors_at_once_s_stops_the_chosen_one_and_q_asks_once(open_ctx, runs, lab, monkeypatch):
    opened = {}
    monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: opened.setdefault(
        device, FakeSerial([f"hi from {device}\n".encode()])))

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: runs_now(app))
        lab.append(ESP2)
        app.refresh_boards()
        await highlight(app, pilot, "boards", "/dev/ttyACM1")
        await pilot.press("m")
        await until(pilot, lambda: len(app.outputs) == 2)
        desk, other = app.outputs
        await until(pilot, lambda: "hi from /dev/ttyACM0" in desk.lines() and "hi from /dev/ttyACM1" in other.lines())
        await pilot.press("q")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == ("2 actions are running (monitor desk, monitor /dev/ttyACM1). "
                                       "Stop them and quit?")
        await pilot.press("n")
        app.select_output(desk)
        await pilot.press("s")
        await until(pilot, lambda: desk.state == "interrupted" and app.busy == "monitor /dev/ttyACM1")
        assert other.state == "running" and opened["/dev/ttyACM0"].closed and not opened["/dev/ttyACM1"].closed
        await pilot.press("q")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "monitor /dev/ttyACM1 is running. Stop it and quit?"
        await pilot.press("y")
        await until(pilot, lambda: other.ui.stop.is_set())

    drive(open_ctx(), scenario)


def test_dialogs_of_two_actions_come_one_after_the_other_and_say_who_asks(open_ctx):
    async def scenario(app, pilot):
        first = ask_in_worker(app, lambda ui: ui.confirm("first?"), "action one")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        second = ask_in_worker(app, lambda ui: ui.confirm("second?"), "action two")
        await pilot.pause(0.3)
        assert app.screen.question == "first?" and app.screen.source == "action one"
        await pilot.press("y")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen) and app.screen.question == "second?")
        assert first == [True] and app.screen.source == "action two"
        await pilot.press("n")
        await until(pilot, lambda: second == [False])

    drive(open_ctx(), scenario)


# --- the tiles: a click, X, z ---------------------------------------------------------------------------------------

def test_the_outputs_are_tiles_and_a_click_chooses_one(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "talk")
        await pilot.press("r")
        first = await ended(pilot, app)
        assert app.query_one(Tile).region.width == app.size.width  # one alone: the whole width
        await highlight(app, pilot, "commands", "bad")
        await pilot.press("r")
        second = await ended(pilot, app)
        tiles = list(app.query(Tile))
        assert [str(t.border_title) for t in tiles] == ["✓ talk", "✗ bad"]
        assert tiles[1].has_class("chosen") and not tiles[0].has_class("chosen")
        await pilot.click(f"#tile-{first.id}")
        await pilot.pause()
        assert app.selected is first and tiles[0].has_class("chosen") and not tiles[1].has_class("chosen")
        await pilot.press("x")
        await pilot.pause()
        assert [t.output for t in app.query(Tile)] == [second] and app.selected is second

    drive(open_ctx(), scenario)


def test_many_tiles_stay_high_enough_to_read_and_big_x_closes_the_ones_that_ended(open_ctx, runs):
    async def scenario(app, pilot):
        for name in ("talk", "bad", "talk", "bad", "long"):
            await highlight(app, pilot, "commands", name)
            await pilot.press("r")
            if name != "long":
                await ended(pilot, app)
        await until(pilot, lambda: len(app.outputs) == 5 and runs_now(app))
        await pilot.pause()
        assert [t.region.height for t in app.query(Tile)] == [TILE_LINES] * 5
        await pilot.press("X")
        await until(pilot, lambda: len(app.query(Tile)) == 1)
        assert [output.ui.name for output in app.outputs] == ["run long"]
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


def test_z_gives_the_window_to_the_tile_chosen_while_the_others_go_on(open_ctx, runs, board_writes):
    port = board_writes(b"one\n")

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: shown_tab(app) is not None and "one" in shown_tab(app).lines())
        monitor = app.selected
        await highlight(app, pilot, "commands", "long")
        await pilot.press("r")
        await until(pilot, lambda: len(app.outputs) == 2 and runs_now(app))
        await pilot.press("z")
        await pilot.pause()
        [tile] = [t for t in app.query(Tile) if t.display]
        assert tile.output is app.selected is not monitor and not app.query_one("#panels").display
        assert tile.region.width == app.size.width and tile.region.height > app.size.height - 4
        port.pieces.append(b"two\n")  # the hidden monitor goes on
        await until(pilot, lambda: "two" in monitor.lines())
        await pilot.press("z")
        await pilot.pause()
        assert len([t for t in app.query(Tile) if t.display]) == 2 and app.query_one("#panels").display
        app.select_output(monitor)
        await pilot.press("z", "s")  # s: the one zoomed
        await until(pilot, lambda: monitor.state == "interrupted")
        assert app.busy == "run long"
        await pilot.press("x")  # closed: back to all the others
        await pilot.pause()
        assert not app.zoomed and app.query_one("#panels").display and len(app.outputs) == 1
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


def test_z_hides_the_panels_and_their_keys_do_nothing_meanwhile(open_ctx, runs):
    async def scenario(app, pilot):
        await pilot.press("z")
        assert "no output to zoom" in app.notified and not app.zoomed
        await highlight(app, pilot, "commands", "talk")
        panel(app, "commands").query_one(DataTable).focus()
        await pilot.press("r")
        await ended(pilot, app)
        before = app.focused
        await pilot.press("z")
        await pilot.pause()
        assert app.zoomed and not app.query_one("#panels").display
        await pilot.press("r", "R", "d", "m", "M", "o", "a", "delete")
        await pilot.pause()
        assert len(app.outputs) == 1 and not app.busy and len(app.screen_stack) == 1
        await pilot.press("z")
        await pilot.pause()
        assert app.focused is before
        await pilot.press("d")
        await until(pilot, lambda: len(app.outputs) == 2)
        await ended(pilot, app)

    drive(open_ctx(), scenario)


# --- the monitor: a board that goes away, the options (o) -----------------------------------------------------------

@pytest.fixture
def desk_leaves(lab, monkeypatch):
    """desk writes "last words" and goes away; desk_leaves(): it is back, and writes "here again"."""
    def gone(size):
        lab.remove(ESP)
        raise serial.SerialException("the device went away")

    first, second = FakeSerial([b"last words\n"]), FakeSerial([b"here again\n"])
    first.read = lambda size: first.pieces.pop(0) if first.pieces else gone(size)
    opened = [first, second]
    monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: opened.pop(0))
    return lambda: lab.append(ESP)


def test_a_monitor_waits_for_its_board_and_goes_on_in_the_same_tile(open_ctx, runs, desk_leaves):
    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: app.selected is not None and app.selected.state == "waiting")
        output = app.selected
        assert output.lines()[-2:] == ["last words",
                                       "familiar: monitor: desk (role nexus) went away: waiting for it (s ends it)"]
        assert str(app.query_one(Tile).border_title) == "↻ monitor desk" and app.tab.dot == "running"
        await pilot.press("x")  # it has not ended
        assert "monitor desk is running: stop it first (s)" in app.notified and app.outputs == [output]
        assert app.port_users("/dev/ttyACM0", None) == []  # something else may use the port meanwhile
        desk_leaves()
        await until(pilot, lambda: output.lines()[-1] == "here again")
        assert output.state == "running" and app.port_users("/dev/ttyACM0", None) == [("monitor desk", True)]
        assert not any("went away" in text for text in app.notified)
        await pilot.press("s")
        assert (await ended(pilot, app)).state == "interrupted"

    drive(open_ctx(), scenario)


def test_s_ends_a_monitor_that_waits(open_ctx, runs, desk_leaves):
    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: app.selected is not None and app.selected.state == "waiting")
        await pilot.press("s")
        await until(pilot, lambda: app.selected.state == "interrupted" and not app.busy)

    drive(open_ctx(), scenario)


def test_a_board_that_does_not_come_back_in_time_is_an_error(open_ctx, runs, desk_leaves):
    ctx = open_ctx()
    ctx.reconnect = "1s"

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: app.selected is not None and app.selected.state == "disconnected")
        assert app.selected.lines()[-1] == "familiar: monitor: desk (role nexus) did not come back within 1s"
        assert app.tab.dot == "failed"

    drive(ctx, scenario)


def test_o_monitors_with_a_save_and_stops_after_the_time(open_ctx, runs, board_writes, home):
    board_writes(b"hello\r\n")

    async def scenario(app, pilot):
        screen = await options(app, pilot, "o", "boards", "desk", save=True, duration="1s")
        assert len(screen.query("#args")) == 0  # a monitor takes no arguments
        await pilot.press("enter")
        tab = await ended(pilot, app)
        assert tab.title_text == "monitor desk" and tab.state == "stopped"
        assert "hello" in tab.lines()
        assert tab.lines()[-1] == "familiar: monitor: stopped after 1s (--duration)"
        files = saved(home)
        assert [f.name.startswith("monitor-desk-") for f in files] == [True]
        assert "hello" in files[0].read_text()
        screen = await options(app, pilot, "o", "boards", "desk")
        assert screen.query_one("#save").value and screen.query_one("#duration", Input).value == "1s"

    drive(open_ctx(), scenario)


def test_o_with_a_restart_first_is_as_shift_m(open_ctx, runs, board_writes):
    port = board_writes()

    async def scenario(app, pilot):
        await options(app, pilot, "o", "boards", "desk", reset=True)
        await pilot.click("#monitor")
        tab = await ended(pilot, app)
        assert tab.state == "error" and "board type 'esp32c6-usb' has no reset" in tab.lines()[-1]
        assert not port.closed  # never opened

    drive(open_ctx(), scenario)


def test_shift_m_without_a_reset_in_the_board_type_is_refused_and_opens_nothing(open_ctx, runs, board_writes):
    port = board_writes()

    async def scenario(app, pilot):
        await pilot.press("M")
        tab = await ended(pilot, app)
        assert tab.state == "error" and "board type 'esp32c6-usb' has no reset" in tab.lines()[-1]
        assert not port.closed  # never opened

    drive(open_ctx(), scenario)


# --- adding a board, its role -----------------------------------------------------------------------------------------

ESP2 = boards.Port("/dev/ttyACM1", "303a", "1001", "AA:BB:CC:00:00:02", "Espressif")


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
        assert boards.load()["bench"].id == "AA:BB:CC:00:00:02"
        assert profiles.roles("default")["bench"] == "node"
        assert "board 'bench' added (esp32c6-usb), role node" in app.notified
        assert ["bench", "node", "ttyACM1", "", "", "esp32c6-usb"] in panel(app, "boards").rows()

    drive(open_ctx(), scenario)


def test_enter_in_the_name_adds_it_without_a_role(open_ctx, lab):
    async def scenario(app, pilot):
        await add_dialog(app, pilot, lab)
        await pilot.press(*"bench", "enter")
        await until(pilot, lambda: not app.busy and "bench" in boards.load())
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
        assert set(boards.load()) == {"desk", "old"}

    drive(open_ctx(), scenario)


def test_a_name_that_looks_like_a_mac_is_added_with_a_warning(open_ctx, lab):
    async def scenario(app, pilot):
        await add_dialog(app, pilot, lab)
        await pilot.press(*"aabbcc000002", "enter")
        await until(pilot, lambda: not app.busy and "aabbcc000002" in boards.load())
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
        await until(pilot, lambda: not app.busy and "bench" in boards.load())
        assert (boards.load()["bench"].type, boards.load()["bench"].id) == ("ch340", CH_ID)
        assert not any(CH_ID in m for m in app.notified) and CH_ID not in log.path_of("default").read_text()

    drive(open_ctx(), scenario)


def test_without_an_identifier_it_is_not_added(open_ctx, ch340):
    async def scenario(app, pilot):
        await add_ch340(app, pilot)
        await pilot.press(*"bench", "enter", "enter")
        await until(pilot, lambda: not app.busy and len(app.screen_stack) == 1)
        assert any("does not present itself" in m for m in app.notified) and "bench" not in boards.load()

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
        await until(pilot, lambda: not app.busy and "bench" in boards.load())
        assert CH_ID not in log.path_of("default").read_text()

    drive(open_ctx(), scenario)


def test_the_type_is_chosen_when_several_fit(open_ctx, ch340, home):
    other = CH_TYPES.replace('"ch340"', '"wroom"')
    (home / "work" / "familiar.toml").write_text(ROLES_PROJECT + CH_TYPES + other)

    async def scenario(app, pilot):
        await add_ch340(app, pilot)
        await pilot.press(*"bench", "enter", "down", "enter")  # the types: the second one
        await pilot.press(*CH_ID, "enter")
        await until(pilot, lambda: not app.busy and "bench" in boards.load())
        assert boards.load()["bench"].type == "wroom"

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
        assert boards.load()["desk"].links == (boards.Link("uart", "1a86", "7523"),)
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
            return boards.load()["desk"]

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
            assert len(boards.load()["desk"].links) == links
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
        await until(pilot, lambda: not app.busy and "bench" in boards.load())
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
        assert "desk" not in boards.load() and "desk" not in profiles.roles("default")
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
        assert "desk" in boards.load() and "board 'desk' was not removed" in app.notified

    drive(open_ctx(), scenario)


def test_delete_on_an_unknown_board_removes_nothing(open_ctx, lab):
    async def scenario(app, pilot):
        await highlight(app, pilot, "boards", "/dev/ttyUSB0")
        await pilot.press("delete")
        await pilot.pause()
        assert len(app.screen_stack) == 1 and "no board of your collection is highlighted" in app.notified

    drive(open_ctx(), scenario)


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


# --- the scripts ------------------------------------------------------------------------------------------------------

@pytest.fixture
def scripts(runs):
    """The scripts folder of runs: one script that says its arguments, one that fails."""
    path = runs / "familiar.toml"
    path.write_text(RUNS + '\n[paths]\nscripts = "tools"\n')
    (runs / "tools").mkdir()
    (runs / "tools" / "hello.sh").write_text('#!/bin/sh\n# Say [hello] to the arguments.\necho "hello $@"\n')
    (runs / "tools" / "fail.sh").write_text("# Fail.\nexit 3\n")
    return runs / "tools"


def script_keys(app):
    """The rows of the panel Scripts: a heading as its text, a script as its first cell."""
    return [cells[0] for _, cells in panel(app, "scripts").shown]


async def to_scripts(app, pilot, path):
    """The panel Scripts shown, the row of the file path highlighted."""
    if app.side != "scripts":
        app.action_show_panel("scripts")
    await pilot.pause()
    await highlight(app, pilot, "scripts", str(path))


def test_c_or_a_click_on_the_title_shows_the_scripts_or_the_commands(open_ctx, scripts):
    async def scenario(app, pilot):
        shown = lambda: [name for name in ("commands", "variants", "scripts") if panel(app, name).display]  # noqa: E731
        assert shown() == ["commands", "variants"]
        await pilot.press("c")
        await pilot.pause()
        assert shown() == ["scripts"] and app.focused.parent is panel(app, "scripts")
        assert script_keys(app) == ["fail.sh", "hello.sh"]  # one folder, nothing used: no headings
        await pilot.click("#scripts", offset=(4, 0))  # Commands in the title
        await pilot.pause()
        assert shown() == ["commands", "variants"]
        await pilot.click("#commands", offset=(15, 0))  # Scripts
        await pilot.pause()
        assert shown() == ["scripts"]

    drive(open_ctx(), scenario)


def test_r_and_big_r_run_the_highlighted_script_and_d_shows_what_would_run(open_ctx, scripts):
    async def scenario(app, pilot):
        await to_scripts(app, pilot, scripts / "hello.sh")
        await pilot.press("r")
        tab = await ended(pilot, app)
        assert tab.title_text == "script hello.sh" and tab.lines() == ["hello ", "familiar: hello.sh: done"]
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, OptionsScreen))
        app.screen.query_one("#args", Input).value = "'a  b' c"
        await pilot.press("enter")
        await until(pilot, lambda: shown_tab(app) is not tab)
        tab = await ended(pilot, app)
        assert tab.title_text == "script hello.sh -- 'a  b' c" and tab.state == "ok"
        assert tab.lines() == ["hello a  b c", "familiar: hello.sh: done"]
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, OptionsScreen))
        assert app.screen.query_one("#args", Input).value == "'a  b' c"  # of the last time
        await pilot.press("escape")
        await pilot.press("d")
        await until(pilot, lambda: shown_tab(app) is not tab)
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: script hello.sh"
        assert tab.lines() == [f"in {scripts.parent}:", f"  bash {scripts / 'hello.sh'}"]

    drive(open_ctx(), scenario)


def test_square_brackets_are_shown_as_they_are_in_the_panels_and_the_titles(open_ctx, scripts):
    boards.save({"desk": boards.Board("desk", "esp32c6-usb", ESP_ID, "[old] [/] cable")})

    async def scenario(app, pilot):
        assert panel(app, "boards").rows()[0][4] == "[old] [/] cable"
        app.notify("[/] said")  # an error may name a file with [ ]
        await pilot.pause()
        assert panel(app, "scripts").rows()[1] == ["hello.sh", "Say [hello] to the arguments."]
        await to_scripts(app, pilot, scripts / "hello.sh")
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, OptionsScreen))
        app.screen.query_one("#args", Input).value = "[a] [/]"
        await pilot.press("enter")
        tab = await ended(pilot, app)
        assert tab.lines()[0] == "hello [a] [/]"
        assert app.query_one(Tile)._border_title.plain == "✓ script hello.sh -- '[a]' '[/]'"

    drive(open_ctx(), scenario)


def test_a_script_that_fails_says_so_and_a_save_has_its_name(open_ctx, scripts, home):
    async def scenario(app, pilot):
        await to_scripts(app, pilot, scripts / "fail.sh")
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, OptionsScreen))
        app.screen.query_one("#save").value = True
        await pilot.pause()
        await pilot.click("#run")
        tab = await ended(pilot, app)
        assert tab.title_text == "script fail.sh" and tab.state == "failed"
        assert tab.lines()[-1] == "familiar: fail.sh: failed with exit code 3"
        assert [f.name.startswith("script-fail-") for f in saved(home)] == [True]

    drive(open_ctx(), scenario)


def test_the_scripts_used_last_come_first_also_in_the_next_tui(open_ctx, scripts):
    async def scenario(app, pilot):
        await to_scripts(app, pilot, scripts / "hello.sh")
        await pilot.press("r")
        await ended(pilot, app)
        assert script_keys(app) == ["── last used (1) ──", "hello.sh", "── tools (2) ──", "fail.sh", "hello.sh"]
        assert panel(app, "scripts").current() == str(scripts / "hello.sh")  # where it was, not in the new section

    async def again(app, pilot):
        await pilot.press("c")
        await pilot.pause()
        assert script_keys(app)[:2] == ["── last used (1) ──", "hello.sh"]
        await pilot.press("r")  # the first row: the one used last
        assert (await ended(pilot, app)).title_text == "script hello.sh"

    drive(open_ctx(), scenario)
    drive(open_ctx(), again)


def test_only_the_last_five_are_shown_and_not_those_that_are_gone():
    rows = [{"name": f"{n}.sh", "help": "", "folder": "tools", "path": f"/t/{n}.sh"} for n in range(8)]
    shown = script_rows([("tools", rows)], ["/gone.sh"] + [f"/t/{n}.sh" for n in (7, 6, 5, 4, 3, 2)])
    assert [cells[0] for _, cells in shown][:7] == ["── last used (5) ──", "7.sh", "6.sh", "5.sh", "4.sh", "3.sh",
                                                    "── tools (8) ──"]
    assert len({key for key, _ in shown}) == len(shown)  # a script in two sections: two rows


def test_each_folder_has_its_section_and_enter_shows_the_details(open_ctx, scripts):
    (scripts.parent / "familiar.toml").write_text(
        RUNS + '\n[paths]\nscripts = "tools"\nscripts_gone = "gone"\nscripts_sd = "sd"\n')
    (scripts.parent / "sd").mkdir()
    (scripts.parent / "sd" / "hello.sh").write_text("# Hello [from] the card.\necho card\n")

    async def scenario(app, pilot):
        await to_scripts(app, pilot, scripts.parent / "sd" / "hello.sh")
        assert script_keys(app) == ["── tools (2) ──", "fail.sh", "hello.sh", "── sd (1) ──", "hello.sh",
                                    "── gone (no such folder) ──"]
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "script sd/hello.sh"
        assert app.screen.lines[0] == "help: Hello [from] the card."
        await pilot.press("escape")
        await pilot.press("r")  # the one highlighted, not the one of the same name
        tab = await ended(pilot, app)
        assert tab.title_text == "script sd/hello.sh" and tab.lines()[0] == "card"
        assert script_keys(app)[:2] == ["── last used (1) ──", "sd/hello.sh"]

    drive(open_ctx(), scenario)


def test_the_description_of_the_highlighted_script_is_under_the_list_only_when_it_has_one(open_ctx, scripts):
    (scripts / "bare.sh").write_text("echo bare\n")
    (scripts / "check.sh").write_text("# Check the [card].\n#\n# Options:\n#   -v  say more\n\necho ok\n")

    async def scenario(app, pilot):
        about = app.query_one("#about")
        assert not about.display
        await to_scripts(app, pilot, scripts / "check.sh")
        assert about.display and str(about.query_one(Static).render()) == (
            "Check the [card].\n\nOptions:\n  -v  say more")
        assert about.region.y >= panel(app, "scripts").region.bottom and about.region.height >= 4
        await highlight(app, pilot, "scripts", str(scripts / "bare.sh"))
        assert not about.display
        await highlight(app, pilot, "scripts", str(scripts / "fail.sh"))
        assert about.display and str(about.query_one(Static).render()) == "Fail."
        await pilot.press("c")
        await pilot.pause()
        assert not about.display and panel(app, "pipelines").display

    drive(open_ctx(), scenario)


def test_without_a_scripts_folder_the_panel_says_how_to_set_it_and_f5_finds_a_new_script(open_ctx, runs, home):
    async def scenario(app, pilot):
        await pilot.press("c", "r")
        assert "no script to run" in app.notified
        assert "no scripts folder" in panel(app, "scripts").note and "Settings, Paths" in panel(app, "scripts").note
        (home / "mine").mkdir()
        profiles.set_path("default", "scripts", str(home / "mine"))
        app._reload_project()
        assert panel(app, "scripts").note == "no scripts"
        (home / "mine" / "new.sh").write_text("# New.\n")
        await pilot.press("f5")
        await pilot.pause()
        assert script_keys(app) == ["new.sh"] and panel(app, "scripts").note == ""

    drive(open_ctx(), scenario)


# --- the groups of the commands, their details ---------------------------------------------------------------------

GROUPED = """\
[familiar]
format = "v1"

[paths]
scripts = "tools"

[[commands]]
name = "talk"
group = "try"
run = ["echo", "hi"]

[[commands]]
name = "check"
help = "the checks"
run = ["{scripts}/check.sh"]

[[commands]]
name = "long"
group = "try"
run = ["sleep", "1"]
"""


def test_the_commands_are_in_their_groups_and_enter_shows_where_their_scripts_are(open_ctx, home):
    (home / "work" / "familiar.toml").write_text(GROUPED)

    async def scenario(app, pilot):
        commands = panel(app, "commands")
        assert commands.headings() == ["── try (2) ──", "── other (1) ──"]
        assert [r[0] for r in commands.rows()] == ["talk", "long", "check"]
        assert commands.current() == "talk"
        await highlight(app, pilot, "commands", "check")
        commands.query_one(DataTable).focus()
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.title_text == "command check"
        assert "arguments: none" in app.screen.lines
        assert "'{scripts}/check.sh'" in app.screen.lines
        assert f"scripts: {tilde(home / 'work' / 'tools')}" in app.screen.lines
        assert "from [paths] of the project; no such folder yet" in app.screen.lines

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
        assert actions.run.command(app.ctx, "check")["paths"][0]["from"] == "profile"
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
        assert [f.name for f in app.screen.folders] == ["save", "history"]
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


# --- the pipelines ----------------------------------------------------------------------------------------------------

PIPELINES = '''[familiar]
format = "v1"

[project]
name = "work"

[[pipelines]]
name = "good"
help = "two steps [that] work"
steps = [{ run = "talk" }, { run = "talk", save = true }]

[[pipelines]]
name = "broken"
steps = [{ run = "bad" }, { run = "talk" }]

[[pipelines]]
name = "slow"
steps = [{ run = "long" }, { run = "talk" }]

[[pipelines]]
name = "watch"
steps = [{ monitor = true, role = "nexus" }]
'''


@pytest.fixture
def pipelines(runs):
    """The project of runs with the pipelines of PIPELINES in a file of their own, both files trusted already."""
    path = runs / "familiar.toml"
    text = RUNS.replace('format = "v1"\n', 'format = "v1"\n\n[project]\npipelines = "pipelines.toml"\n', 1)
    assert text != RUNS
    path.write_text(text)
    (runs / "pipelines.toml").write_text(PIPELINES)
    trust.trust("default", path)
    trust.trust("default", runs / "pipelines.toml")
    return runs


async def to_pipelines(app, pilot, name):
    app.action_show_panel("pipelines")
    await pilot.pause()
    await highlight(app, pilot, "pipelines", name)


def test_the_pipelines_come_after_the_scripts_with_their_steps_under_them(open_ctx, pipelines):
    async def scenario(app, pilot):
        await pilot.press("c", "c")
        await pilot.pause()
        names = ("commands", "variants", "scripts", "pipelines", "steps")
        assert [name for name in names if panel(app, name).display] == ["pipelines", "steps"]
        assert app.focused.parent is panel(app, "pipelines")
        assert panel(app, "pipelines").rows()[0] == ["good", "", "two steps [that] work"]
        assert panel(app, "steps").rows() == [["1", "talk"], ["2", "talk"]]
        await highlight(app, pilot, "pipelines", "broken")
        assert panel(app, "steps").rows() == [["1", "bad"], ["2", "talk"]]
        await pilot.press("c")
        assert app.side == "commands"

    drive(open_ctx(), scenario)


def test_r_runs_a_pipeline_in_one_output_and_the_panel_shows_how_it_ended(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "good")
        await pilot.press("r")
        tab = await ended(pilot, app)
        lines = tab.lines()
        assert tab.title_text == "pipeline good" and tab.state == "ok" and len(app.outputs) == 1
        assert "familiar: [1/2] talk" in lines and "familiar: [2/2] talk" in lines
        assert any(line.startswith("pipeline good: ok") for line in lines)
        assert panel(app, "pipelines").rows()[0][1].startswith("ok, ")

    drive(open_ctx(), scenario)


def test_a_pipeline_that_fails_and_one_that_is_stopped(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "broken")
        await pilot.press("r")
        tab = await ended(pilot, app)
        assert tab.state == "failed" and tab.lines()[-1].split()[:4] == ["2.", "talk", "not", "run"]
        await pilot.press("0")  # Main: the panels
        await highlight(app, pilot, "pipelines", "slow")
        await pilot.press("r")
        await until(pilot, lambda: runs_now(app))
        await pilot.press("s")
        tab = await ended(pilot, app)
        assert tab.state == "interrupted"

    drive(open_ctx(), scenario)


def test_a_monitor_waits_until_the_whole_pipeline_ends(open_ctx, pipelines, board_writes):
    path = pipelines / "pipelines.toml"
    path.write_text(PIPELINES + '\n[[pipelines]]\nname = "update"\n'
                                'steps = [{ run = "flash", variant = "small", role = "nexus" }, { run = "long" }]\n')
    trust.trust("default", path)
    board_writes()

    async def scenario(app, pilot):
        await pilot.press("m")
        await until(pilot, lambda: runs_now(app))
        monitor = app.selected
        await to_pipelines(app, pilot, "update")
        await pilot.press("r")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: app.selected is not monitor and "familiar: [2/2] long" in app.selected.lines())
        await pilot.pause(0.5)  # the flash has ended, the pipeline has not
        assert monitor.state == "waiting"
        await pilot.press("s")
        await until(pilot, lambda: monitor.state == "running" and app.busy == "monitor desk")
        monitor.ui.stop.set()
        await until(pilot, lambda: not app.busy)

    drive(open_ctx(), scenario)


@pytest.fixture
def two_boards(pipelines, lab):
    """desk and shelf connected, both with the role nexus, and pipelines that work on them at once: "both" (a command,
    then another one), "lanes" (two other pipelines side by side) and "wait" (it lasts)."""
    lab.append(ESP2)
    boards.save({"desk": boards.Board("desk", "esp32c6-usb", ESP_ID),
                 "shelf": boards.Board("shelf", "esp32c6-usb", ESP2.serial)})
    profiles.set_role("default", "shelf", "nexus")
    path = pipelines / "familiar.toml"
    path.write_text(path.read_text() + """
[[commands]]
name = "whoami"
board = true
run = ["echo", "I am", "{board}"]

[[commands]]
name = "only-desk"
board = true
run = ["sh", "-c", "sleep 0.5; test $0 = desk", "{board}"]

[[commands]]
name = "hold"
board = true
run = ["sleep", "30"]
""")
    file = pipelines / "pipelines.toml"
    file.write_text(PIPELINES + """
[[pipelines]]
name = "both"
steps = [{ run = "whoami", role = "nexus", parallel = true }, { run = "only-desk", role = "nexus", parallel = true }]

[[pipelines]]
name = "lanes"
steps = [{ parallel = [{ pipeline = "good" }, { pipeline = "speak" }] }]

[[pipelines]]
name = "speak"
steps = [{ run = "whoami", role = "nexus", parallel = true }]

[[pipelines]]
name = "wait"
steps = [{ run = "hold", role = "nexus", parallel = true }]
""")
    trust.trust("default", path)
    trust.trust("default", file)


async def start_pipeline(app, pilot, name):
    await to_pipelines(app, pilot, name)
    await pilot.press("r")
    await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
    await pilot.press("y")


def test_boards_at_once_have_a_tile_each_for_all_the_steps(open_ctx, two_boards):
    async def scenario(app, pilot):
        await start_pipeline(app, pilot, "both")
        await until(pilot, lambda: len(app.outputs) == 3 and not app.busy)
        course, *parts = app.tab.outputs
        desk, shelf = sorted(parts, key=lambda output: output.title_text)
        assert [course.title_text, desk.title_text, shelf.title_text] == [
            "pipeline both", "desk · pipeline both", "shelf · pipeline both"]
        assert [course.state, desk.state, shelf.state] == ["failed", "ok", "failed"]
        assert "I am desk" in desk.lines() and "I am shelf" in shelf.lines() and "I am desk" not in course.lines()
        assert "familiar: [2/2] only-desk on desk" in desk.lines()  # the second step in the same tile
        assert "familiar: desk | [2/2] only-desk on desk" in course.lines()
        assert "familiar: desk | ok" in course.lines() and "familiar: shelf | failed" in course.lines()
        assert app.selected is course and app.tab.title == "1: pipeline both"

    drive(open_ctx(), scenario)


def test_a_lane_has_one_tile_also_for_its_boards(open_ctx, two_boards):
    async def scenario(app, pilot):
        await start_pipeline(app, pilot, "lanes")
        await until(pilot, lambda: len(app.outputs) == 3 and not app.busy)
        lanes = {output.title_text: output for output in app.tab.outputs[1:]}
        assert set(lanes) == {"good · pipeline lanes", "speak · pipeline lanes"}
        lines = lanes["speak · pipeline lanes"].lines()
        assert "desk  | I am desk" in lines and "shelf | I am shelf" in lines

    drive(open_ctx(), scenario)


def test_s_on_the_tile_of_a_board_stops_the_whole_pipeline(open_ctx, two_boards):
    async def scenario(app, pilot):
        await start_pipeline(app, pilot, "wait")
        await until(pilot, lambda: len(app.outputs) == 3 and all(o.state == "running" for o in app.outputs))
        app.select_output(app.tab.outputs[1])
        await pilot.press("s")
        await until(pilot, lambda: not app.busy)
        assert [output.state for output in app.tab.outputs] == ["interrupted"] * 3
        await pilot.press("X")
        await until(pilot, lambda: not app.outputs)

    drive(open_ctx(), scenario)


# --- the tabs: 0 to 9, t, their dots and names ----------------------------------------------------------------------

def tabs(app):
    """(number, name, dot, how many outputs) of every tab."""
    return [(tab.number, tab.name, tab.dot, len(tab.outputs)) for tab in app.tabs]


def test_a_pipeline_has_a_tab_of_its_own_that_goes_with_its_last_output(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "good")
        await pilot.press("r")
        await ended(pilot, app)
        assert tabs(app) == [(0, "Main", None, 0), (1, "pipeline good", None, 1)]
        assert app.tab.number == 1 and not app.query_one("#panels").display
        await pilot.press("r", "m", "c")  # no panels, so their keys do nothing
        await pilot.pause()
        assert not app.busy and app.side == "pipelines"
        await pilot.press("0")
        await pilot.pause()
        assert app.tab.number == 0 and app.query_one("#panels").display
        await pilot.press("r")  # the same one again: the same tab
        await until(pilot, lambda: len(app.outputs) == 2)
        await ended(pilot, app)
        assert app.tab.number == 1 and tabs(app)[1:] == [(1, "pipeline good", None, 2)]
        await pilot.press("X")
        await until(pilot, lambda: app.tab.number == 0)
        assert tabs(app) == [(0, "Main", None, 0)]
        await pilot.press("5")  # no such tab
        await pilot.pause()
        assert app.tab.number == 0

    drive(open_ctx(), scenario)


def test_the_dot_of_a_tab_says_what_happens_in_it_and_an_error_blinks_until_it_is_seen(open_ctx, pipelines):
    async def scenario(app, pilot):
        def label():
            return str(app.query_one("#bar-tab-1", Button).label)

        await to_pipelines(app, pilot, "slow")
        await pilot.press("r")
        await until(pilot, lambda: app.tab.number == 1 and runs_now(app))
        output = app.selected
        assert app.tab.dot == "running" and label() == "│ 1: pipeline slow ●"
        await pilot.press("0")
        await pilot.pause()
        app.mark_output(output, "failed")  # as when a step fails
        assert app.tabs[1].dot == "failed" and app.tabs[1].alert
        await until(pilot, lambda: label() == "│ 1: pipeline slow  ")
        await until(pilot, lambda: label() == "│ 1: pipeline slow ●")
        [dot] = app.query_one("#bar-tab-1", Button).label.spans
        assert dot.style == "$error"
        await pilot.click("#bar-tab-1")
        await until(pilot, lambda: app.tab.number == 1)
        assert app.tab.dot == "failed" and not app.tab.alert
        output.ui.stop.set()
        await until(pilot, lambda: not app.busy)
        assert output.state == "interrupted" and app.tab.dot is None  # stopped by the user: not an error

    drive(open_ctx(), scenario)


def test_an_output_of_main_does_not_take_the_user_from_another_tab(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "good")
        await pilot.press("r")
        await ended(pilot, app)

        def action(ctx):
            app.from_thread(app._new_output, ctx.ui, "late").line("hello")

        app.work("test", action, lambda result: None)
        await until(pilot, lambda: not app.busy)
        assert app.tab.number == 1 and tabs(app)[0] == (0, "Main", "running", 1)
        await pilot.press("0")
        await until(pilot, lambda: app.tab.number == 0)
        assert app.selected.title_text == "late" and app.selected.lines() == ["hello"]

    drive(open_ctx(), scenario)


async def new_tab(app, pilot, name):
    """t, + new tab when there are other tabs already, and its name."""
    await pilot.press("t")
    await until(pilot, lambda: isinstance(app.screen, (ChooseScreen, TabNameScreen)))
    if isinstance(app.screen, ChooseScreen):
        await pilot.press("end", "enter")
        await until(pilot, lambda: isinstance(app.screen, TabNameScreen))
    app.screen.query_one(Input).value = name
    await pilot.press("enter")


def test_t_moves_a_monitor_to_a_new_tab_where_it_goes_on_and_back(open_ctx, runs, board_writes):
    port = board_writes(b"one\n")

    async def scenario(app, pilot):
        await pilot.press("t")
        assert "no output to move" in app.notified
        await pilot.press("m")
        await until(pilot, lambda: shown_tab(app) is not None and "one" in shown_tab(app).lines())
        monitor = app.selected
        await new_tab(app, pilot, "monitors")
        await until(pilot, lambda: tabs(app) == [(0, "Main", None, 0), (1, "monitors", "running", 1)])
        assert app.tab.number == 0 and app.query_one("#panels").display  # the user stays
        port.pieces.append(b"two\n")
        await until(pilot, lambda: "two" in monitor.lines())
        await pilot.press("1")
        await until(pilot, lambda: app.tab.number == 1)
        await until(pilot, lambda: monitor.log is not None
                    and [line.text.rstrip() for line in monitor.log.lines] == monitor.lines())  # all, on the screen
        await pilot.press("t")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == ["0: Main", "+ new tab"]
        await pilot.press("enter")
        await until(pilot, lambda: tabs(app) == [(0, "Main", "running", 1)])  # the empty tab is gone
        assert app.tab.number == 0 and app.selected is monitor
        await pilot.press("s")
        await ended(pilot, app)

    drive(open_ctx(), scenario)


def test_a_double_click_in_a_window_chooses_once(open_ctx, runs):
    async def scenario(app, pilot):
        app._new_tab("monitors")
        await pilot.press("d")
        await ended(pilot, app)
        await pilot.press("t")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        await pilot.click(OptionList, offset=(3, 1), times=2)
        await until(pilot, lambda: len(app.tabs[1].outputs) == 1)
        await pilot.pause()
        assert tabs(app) == [(0, "Main", None, 0), (1, "monitors", None, 1)] and len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_a_window_does_not_close_the_one_that_came_over_it(open_ctx):
    async def scenario(app, pilot):
        under, over = InfoScreen("under", ()), InfoScreen("over", ())
        app.push_screen(under)
        app.push_screen(over)
        await pilot.pause()
        under.dismiss(None)
        await pilot.pause()
        assert app.screen is over and len(app.screen_stack) == 3

    drive(open_ctx(), scenario)


def test_the_tab_name_must_be_new_and_a_renamed_tab_still_gets_its_pipeline(open_ctx, pipelines):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "rename_tab")
        await until(pilot, lambda: any("Main keeps its name" in m for m in app.notified))
        await to_pipelines(app, pilot, "good")
        await pilot.press("r")
        await ended(pilot, app)
        await from_menu(app, pilot, "rename_tab")
        await until(pilot, lambda: isinstance(app.screen, TabNameScreen))
        assert app.screen.query_one(Input).value == "pipeline good"
        app.screen.query_one(Input).value = "Main"
        await pilot.press("enter")
        await pilot.pause()
        assert str(app.screen.query_one("#error", Static).content) == "there is a tab Main already"
        app.screen.query_one(Input).value = "smoke"
        await pilot.press("enter")
        await until(pilot, lambda: tabs(app)[1] == (1, "smoke", None, 1))
        await pilot.press("0")
        await until(pilot, lambda: app.tab.number == 0)
        await pilot.press("r")
        await until(pilot, lambda: len(app.outputs) == 2)
        await ended(pilot, app)
        assert tabs(app) == [(0, "Main", None, 0), (1, "smoke", None, 2)]

    drive(open_ctx(), scenario)


def test_a_tab_without_a_name_is_its_number(open_ctx, runs):
    async def scenario(app, pilot):
        for number in (1, 2):
            await pilot.press("d")
            await until(pilot, lambda: len(app.outputs) == number)
            await ended(pilot, app)
            await new_tab(app, pilot, "")
            await until(pilot, lambda: len(app.tabs) == number + 1 and not app.tabs[0].outputs)
        assert [str(app.query_one(f"#bar-tab-{n}", Button).label) for n in (1, 2)] == ["│ 1:", "│ 2:"]

    drive(open_ctx(), scenario)


def test_with_every_number_taken_there_is_no_new_tab(open_ctx, pipelines):
    async def scenario(app, pilot):
        for number in range(1, 10):
            app._new_tab(f"tab {number}")
        await to_pipelines(app, pilot, "good")
        await pilot.press("r")  # no tab left for it: Main
        await ended(pilot, app)
        assert app.tab.number == 0 and len(app.tabs) == 10 and len(app.tab.outputs) == 1
        await pilot.press("t")
        await until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        assert app.screen.options == [f"{n}: tab {n}" for n in range(1, 10)]

    drive(open_ctx(), scenario)


# --- the pipelines: d, R, the question, the details -----------------------------------------------------------------

def test_d_shows_what_a_pipeline_would_run_and_its_problems(open_ctx, pipelines, monkeypatch):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "watch")
        await pilot.press("d")
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: pipeline watch" and tab.state == "ok"
        assert any("desk  /dev/ttyACM0" in line for line in tab.lines())
        monkeypatch.setattr(boards, "scan", lambda: [])
        await pilot.press("d")
        await until(pilot, lambda: shown_tab(app) is not tab)
        tab = await ended(pilot, app)
        assert tab.state == "error" and any("no connected board with the role nexus" in line for line in tab.lines())

    drive(open_ctx(), scenario)


def test_a_pipeline_on_a_board_asks_once_and_a_no_runs_nothing(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "watch")
        await pilot.press("r")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Run pipeline watch?"
        await pilot.press("n")
        tab = await ended(pilot, app)
        assert tab.state == "error" and "familiar: nothing was done" in tab.lines()
        assert panel(app, "pipelines").rows()[3][1] == ""  # not in the history

    drive(open_ctx(), scenario)


def test_big_r_says_that_the_options_are_in_the_file(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "good")
        await pilot.press("R")
        await pilot.pause()
        assert any("they are in its file" in m for m in app.notified) and len(app.screen_stack) == 1

    drive(open_ctx(), scenario)


def test_enter_shows_the_steps_and_the_history_of_a_pipeline_and_the_menu_view_all_of_them(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "broken")
        await pilot.press("r")
        await ended(pilot, app)
        await pilot.press("0")  # Main: the panels
        await highlight(app, pilot, "pipelines", "broken")
        panel(app, "pipelines").query_one(DataTable).focus()
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        steps, past_runs = app.screen.sections
        assert (steps.title, past_runs.title) == ("Steps", "History")
        assert [row.value for row in steps.rows[2:]] == ["bad", "talk"]
        run, = past_runs.rows
        assert run.value.startswith("failed, ") and run.hint == "at step 1, bad" and run.kind == "problem"
        await pilot.press("escape")
        await pilot.pause()
        await from_menu(app, pilot, "history")
        await until(pilot, lambda: isinstance(app.screen, InfoScreen))
        assert app.screen.sections[2].title == "Pipelines"
        assert app.screen.sections[2].rows[0].value.startswith("broken: failed, ")

    drive(open_ctx(), scenario)


def test_a_project_without_pipelines_says_how_to_have_them(open_ctx, runs):
    async def scenario(app, pilot):
        assert 'pipelines = "pipelines.toml"' in panel(app, "pipelines").note and panel(app, "steps").rows() == []
        app.action_show_panel("pipelines")
        await pilot.press("r")
        await pilot.pause()
        assert "no pipeline to run" in app.notified

    drive(open_ctx(), scenario)


def test_the_buttons_of_a_long_question_are_in_sight_and_the_arrows_scroll_the_details(open_ctx):
    async def scenario(app, pilot):
        ask_in_worker(app, lambda ui: ui.confirm("Run it?", [f"line {n}" for n in range(60)]))
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.pause()
        box = app.screen.query_one("Vertical").content_region
        assert all(box.contains_region(button.region) for button in app.screen.query("Button"))
        await pilot.press("pagedown", "down")
        await pilot.pause()
        assert app.screen.query_one("VerticalScroll").scroll_y == 11
        await pilot.press("escape")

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
    boards.save({name: boards.Board(name, "xiao-esp32c6", f"SECRET-{name}") for name in ("xiao-1", "xiao-2", "desk")})
    profiles.ensure_default()
    profiles.set_role("default", "desk", "sample")


async def open_library(app, pilot):
    await pilot.press("f2")
    await until(pilot, lambda: isinstance(app.screen, MenuScreen))
    await pilot.press(*["down"] * [title for title, _ in MENUS].index("Library"), "enter")
    await until(pilot, lambda: isinstance(app.screen, LibraryScreen))
    await pilot.pause()


def library_rows(app, kind):
    shown = app.screen.query_one(f"#{kind}-list", OptionList)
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
        await pilot.press(*"LAB")  # any case; a project too
        await until(pilot, lambda: library_rows(app, "boards") == ["desk    xiao-esp32c6  Imp Lab (sample)"])
        assert len(library_rows(app, "modules")) == 2
        await pilot.press(*"zz", "enter")  # nothing to open
        await until(pilot, lambda: library_rows(app, "modules") == ["nothing found"])
        assert isinstance(app.screen, LibraryScreen)
        await pilot.press(*["backspace"] * 5)
        await until(pilot, lambda: len(library_rows(app, "boards")) == 3)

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


# --- a new pipeline ---------------------------------------------------------------------------------------------------

async def new_pipeline(app, pilot):
    await from_menu(app, pilot, "pipeline_create")
    await until(pilot, lambda: isinstance(app.screen, PipelineScreen))
    await pilot.pause()


async def press_button(app, pilot, name):
    app.screen.query_one(f"#{name}", Button).press()
    await pilot.pause()


async def add_step(app, pilot, kind, name=None, **fields):
    """Add a step: choose what it does, then fill the fields (by their id) of its form."""
    await press_button(app, pilot, "add")
    await until(pilot, lambda: isinstance(app.screen, WhatScreen))
    await choose_what(app, pilot, kind, name)
    await fill(app, pilot, **fields)
    await press_button(app, pilot, "ok")


async def choose_what(app, pilot, kind, name=None):
    """In the window of what a step does: to the tab of the kind, down to the name, Enter."""
    kinds = list(app.screen.kinds)
    for number in range(1, kinds.index(kind) + 1):
        await pilot.press("right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == kinds[number]
                    and app.focused is app.screen.query_one(f"#{kinds[number]} OptionList"))
    rows = [row["name"] for row in app.screen.kinds[kind][1]]
    await pilot.press(*["down"] * rows.index(name or "monitor"), "enter")
    await until(pilot, lambda: isinstance(app.screen, StepScreen))


async def fill(app, pilot, **fields):
    for key, value in fields.items():
        app.screen.query_one(f"#{key}").value = value
    await pilot.pause()


def step_lines(app):
    shown = app.screen.query_one(OptionList)
    return [str(shown.get_option_at_index(i).prompt) for i in range(shown.option_count)]


def test_a_new_pipeline_is_made_of_steps_and_gets_the_role_of_the_board(open_ctx, pipelines):
    before = (pipelines / "pipelines.toml").read_text()

    async def scenario(app, pilot):
        await new_pipeline(app, pilot)
        await pilot.press(*"mine", "enter", *"my own")
        await add_step(app, pilot, "run", "talk", save=True)
        await add_step(app, pilot, "monitor", board=("desk", "nexus", False), duration="20s", parallel=True)
        await add_step(app, pilot, "pipeline", "good", together=True, delay="5s")
        assert step_lines(app) == [" 1. talk  (save the output)",
                                   " 2. monitor  (role nexus, all its boards at once, for 20s)",
                                   "  + pipeline good  (wait 5s before)"]
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert "Write it to pipelines.toml?" == app.screen.question
        assert (pipelines / "pipelines.toml").read_text() == before
        await pilot.press("n")  # back to the window, with all of it
        await until(pilot, lambda: isinstance(app.screen, PipelineScreen))
        assert len(step_lines(app)) == 3
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: app.side == "pipelines" and panel(app, "pipelines").current() == "mine")
        assert panel(app, "steps").rows() == [["1", "talk"], ["2", "monitor + pipeline good"]]

    drive(open_ctx(), scenario)
    text = (pipelines / "pipelines.toml").read_text()
    assert text.startswith(before) and "desk" not in text
    assert text[len(before):] == '''
[[pipelines]]
name = "mine"
help = "my own"
steps = [
    { run = "talk", save = true },
    { parallel = [
        { monitor = true, role = "nexus", duration = "20s" },
        { pipeline = "good", delay = "5s" },
    ] },
]
'''


def test_an_error_comes_back_to_the_new_pipeline_and_nothing_is_lost(open_ctx, pipelines):
    async def scenario(app, pilot):
        await new_pipeline(app, pilot)
        await pilot.press(*"good")  # there is one
        await add_step(app, pilot, "run", "talk")
        await press_button(app, pilot, "save")
        assert "this name is used twice" in str(app.screen.query_one("#error", Static).content)
        assert step_lines(app) == [" 1. talk"] and app.screen.query_one("#name", Input).value == "good"
        app.screen.query_one(OptionList).focus()
        await pilot.press("enter")  # the step changes
        await until(pilot, lambda: isinstance(app.screen, StepScreen))
        await fill(app, pilot, duration="soon")
        await press_button(app, pilot, "ok")
        assert isinstance(app.screen, StepScreen) and str(app.screen.query_one("#error", Static).content)
        await fill(app, pilot, duration="5s")
        await press_button(app, pilot, "ok")
        assert step_lines(app) == [" 1. talk  (for 5s)"]
        await pilot.press("escape")  # there are steps: it asks
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("n")
        await until(pilot, lambda: isinstance(app.screen, PipelineScreen))

    drive(open_ctx(), scenario)


def test_the_steps_of_a_new_pipeline_move_and_go(open_ctx, pipelines):
    async def scenario(app, pilot):
        await new_pipeline(app, pilot)
        await add_step(app, pilot, "run", "talk")
        await add_step(app, pilot, "run", "bad", together=True)
        await press_button(app, pilot, "up")  # the first one has none to start together with
        assert step_lines(app) == [" 1. bad", " 2. talk"]
        await press_button(app, pilot, "remove")
        assert step_lines(app) == [" 1. talk"]

    drive(open_ctx(), scenario)


def test_what_a_step_does_is_in_a_tab_for_each_kind(open_ctx, pipelines):
    async def scenario(app, pilot):
        await new_pipeline(app, pilot)
        await press_button(app, pilot, "add")
        await until(pilot, lambda: isinstance(app.screen, WhatScreen))
        assert [title for title, _, _ in app.screen.kinds.values()] == ["Commands", "Monitor", "Scripts", "Pipelines"]
        await pilot.press("right", "right")
        await until(pilot, lambda: app.screen.query_one(TabbedContent).active == "script")
        await pilot.press("enter")  # the project has no scripts: nothing to choose
        await pilot.pause()
        assert isinstance(app.screen, WhatScreen)
        await pilot.press("escape")
        await until(pilot, lambda: isinstance(app.screen, PipelineScreen))
        assert step_lines(app) == ["no steps yet: Add step"]

    drive(open_ctx(), scenario)


def test_a_board_without_a_role_cannot_be_chosen_for_a_step(open_ctx, pipelines):
    async def scenario(app, pilot):
        await new_pipeline(app, pilot)
        await press_button(app, pilot, "add")
        await until(pilot, lambda: isinstance(app.screen, WhatScreen))
        await choose_what(app, pilot, "monitor")
        await pilot.pause()
        assert [value[0] for _, value in app.screen._board_options()] == ["desk"]
        told = str(app.screen.query_one("#role", Static).content)
        assert "role nexus: every connected board with it; now: desk" in told
        assert "no role yet, so not here: old" in told

    drive(open_ctx(), scenario)


def test_the_first_pipeline_of_a_project_makes_the_file(open_ctx, runs):
    async def scenario(app, pilot):
        await new_pipeline(app, pilot)
        await pilot.press(*"first")
        await add_step(app, pilot, "run", "talk")
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Make pipelines.toml with it, and name the file in familiar.toml?"
        assert not (runs / "pipelines.toml").exists()
        await pilot.press("y")
        await until(pilot, lambda: app.side == "pipelines" and panel(app, "pipelines").current() == "first")

    drive(open_ctx(), scenario)
    assert 'pipelines = "pipelines.toml"' in (runs / "familiar.toml").read_text()


# --- a new command ----------------------------------------------------------------------------------------------------

async def new_command(app, pilot):
    await from_menu(app, pilot, "command_create")
    await until(pilot, lambda: isinstance(app.screen, CommandScreen))
    await pilot.pause()


def command_error(app):
    return str(app.screen.query_one("#error", Static).content)


def test_a_new_command_is_written_after_a_yes_and_is_in_the_panel(open_ctx, runs):
    path = runs / "familiar.toml"
    before = path.read_text()

    async def scenario(app, pilot):
        await new_command(app, pilot)
        await pilot.press(*"mine")
        app.screen.query_one(TextArea).text = "echo 'a b' \\\n  -- x"
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Write it to familiar.toml?" and path.read_text() == before
        await pilot.press("n")  # back to the window, with all of it
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        assert app.screen.query_one("#name", Input).value == "mine"
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1 and panel(app, "commands").current() == "mine")

    drive(open_ctx(), scenario)
    assert path.read_text() == before + (
        '\n[[commands]]\nname = "mine"\ngroup = "build"\nrun = ["echo", "a b", "--", "x"]\n')


def test_a_flash_from_the_details_of_a_board_asks_before_it_runs(open_ctx, runs):
    async def scenario(app, pilot):
        await open_board(app, pilot, "desk")
        await press_button(app, pilot, "command")
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        await pilot.pause()
        assert app.screen.query_one("#interrupts").display
        await fill(app, pilot, name="put", group="nordic")
        text = app.screen.query_one(TextArea)
        text.insert("flash --to ")
        await press_button(app, pilot, "port")
        assert text.text == "flash --to {port}" and app.focused is text
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert not any("warning" in line for line in app.screen.details)
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1)
        command = app.ctx.project.commands["put"]
        assert command.board and command.interrupts == FLASH_STOPS and command.group == "nordic"

    drive(open_ctx(), scenario)


def test_what_it_is_changes_the_fields_and_a_warning_is_in_the_question(open_ctx, runs):
    async def scenario(app, pilot):
        await new_command(app, pilot)
        screen = app.screen
        assert not screen.query_one("#interrupts").display
        assert screen.query_one("#group", Input).placeholder == "its group (empty: build)"
        screen.query(RadioButton)[2].value = True
        await until(pilot, lambda: screen.kind == "other")
        await fill(app, pilot, name="look")
        screen.query_one(TextArea).text = "cat {port}"
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert "no question before it runs" in app.screen.details[0]
        assert not any(line.startswith("group") for line in app.screen.details)

    drive(open_ctx(), scenario)


def test_an_error_stays_in_the_new_command_and_esc_asks(open_ctx, runs):
    before = (runs / "familiar.toml").read_text()

    async def scenario(app, pilot):
        await new_command(app, pilot)
        await fill(app, pilot, name="talk")  # there is one
        text = app.screen.query_one(TextArea)
        for command, message in (("a && b", "needs a shell"), ("echo", "this name is used twice")):
            text.text = command
            await press_button(app, pilot, "save")
            assert message in command_error(app) and text.text == command
        await pilot.press("escape")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1)

    drive(open_ctx(), scenario)
    assert (runs / "familiar.toml").read_text() == before


def test_the_buttons_of_a_new_command_are_in_sight_in_a_small_terminal(open_ctx, runs):
    async def scenario(app, pilot):  # 80x24, with the field of a flash
        app.action_command_create("flash")
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        await pilot.pause()
        assert all(app.screen.region.contains_region(button.region) for button in app.screen.query(Button))

    drive(open_ctx(), scenario)
