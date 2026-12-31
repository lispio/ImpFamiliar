# SPDX-License-Identifier: Apache-2.0
"""The TUI: the monitor (m, M, o), the tiles of the outputs (a click, X, z), a board that goes away. Needs [tui]."""

import pytest
import serial

pytest.importorskip("textual")

from textual.widgets import DataTable, Input  # noqa: E402

from familiar.boards import monitor as serial_monitor  # noqa: E402
from familiar.config import trust  # noqa: E402
from familiar.tui.output import Tile  # noqa: E402
from familiar.tui.tabs import TILE_LINES  # noqa: E402
from familiar.tui.ui import ConfirmScreen  # noqa: E402

from data import ESP, ESP2, RUNS  # noqa: E402
from fakes import FakeSerial  # noqa: E402
from tui_helpers import (ask_in_worker, drive, ended, highlight, options, panel, runs_now, saved,  # noqa: E402
                         shown_tab, until)


# --- the monitor: m, M ------------------------------------------------------------------------------------------------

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
