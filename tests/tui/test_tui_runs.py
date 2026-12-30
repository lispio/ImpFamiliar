# SPDX-License-Identifier: Apache-2.0
"""The TUI: runs of a command (r, R, d, s, x) and the tabs (0 to 9, t, their dots and names). Needs [tui]."""

import pytest

pytest.importorskip("textual")

from textual.widgets import Button, Input, OptionList, Static  # noqa: E402

from familiar.config import trust  # noqa: E402
from familiar.tui.dialogs.common import TabNameScreen  # noqa: E402
from familiar.tui.info import InfoScreen  # noqa: E402
from familiar.tui.output import Tile  # noqa: E402
from familiar.tui.ui import ChooseScreen, ConfirmScreen  # noqa: E402
from familiar.utils import context  # noqa: E402

from data import RUNS  # noqa: E402
from tui_helpers import (drive, ended, from_menu, highlight, options, runs_now, saved, shown_tab,  # noqa: E402
                         to_pipelines, until)


# --- runs: r, d, s, x and the tabs ----------------------------------------------------------------------------------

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


def test_q_with_a_tile_open_asks_first_and_no_has_the_focus(open_ctx, runs):
    async def scenario(app, pilot):
        await highlight(app, pilot, "commands", "talk")
        await pilot.press("r")
        await ended(pilot, app)
        await pilot.press("q")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == ("1 tile(s) open in 1 tab(s): what they show goes when familiar closes (only a "
                                       "save keeps it). Quit?")
        await pilot.press("enter")  # No
        await until(pilot, lambda: not isinstance(app.screen, ConfirmScreen))
        assert app.return_code is None
        await pilot.press("q")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: app.return_code == 0)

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


def test_outputs_in_tabs_give_each_command_a_tab_of_its_own_and_the_user_stays_in_main(open_ctx, runs):
    async def scenario(app, pilot):
        await from_menu(app, pilot, "outputs_in_tabs")
        await until(pilot, lambda: app.outputs_in_tabs)
        assert 'outputs = "tabs"' in context.user_file().read_text()
        await highlight(app, pilot, "commands", "talk")
        await pilot.press("r")
        await until(pilot, lambda: not app.busy and len(app.tabs) == 2)
        assert app.tab.number == 0 and (tabs(app)[1][1], tabs(app)[1][3]) == ("talk", 1)  # Main stays shown
        await pilot.press("d")  # a dry run of the same command: the same tab
        await until(pilot, lambda: not app.busy and tabs(app)[1][3] == 2)
        await highlight(app, pilot, "commands", "say")
        await pilot.press("r")
        await until(pilot, lambda: not app.busy and len(app.tabs) == 3)
        assert tabs(app)[2][1] == "say" and not app.tabs[0].outputs
        await from_menu(app, pilot, "outputs_in_tabs")  # back to Main
        await until(pilot, lambda: not app.outputs_in_tabs)
        assert "outputs" not in context.user_file().read_text()
        await pilot.press("r")
        await until(pilot, lambda: not app.busy and len(app.tabs[0].outputs) == 1)
        assert len(app.tabs) == 3

    drive(open_ctx(), scenario)
