# SPDX-License-Identifier: Apache-2.0
"""The TUI: the scripts, the groups of the commands, the pipelines (r, d, R, the question, the details, boards at
once). Needs [tui]."""

import pytest

pytest.importorskip("textual")

from textual.widgets import DataTable, Input, Static  # noqa: E402

from familiar.boards import inventory, usb  # noqa: E402
from familiar.config import profiles, trust  # noqa: E402
from familiar.tui.dialogs.common import OptionsScreen, PipelineOptionsScreen  # noqa: E402
from familiar.tui.info import InfoScreen, tilde  # noqa: E402
from familiar.tui.output import Tile  # noqa: E402
from familiar.tui.panels import script_rows  # noqa: E402
from familiar.tui.ui import ConfirmScreen  # noqa: E402

from data import ESP2, ESP_ID, GROUPED, PIPELINES, RUNS  # noqa: E402
from tui_helpers import (ask_in_worker, drive, ended, from_menu, highlight, panel, runs_now, saved,  # noqa: E402
                         shown_tab, to_pipelines, until)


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
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID, "[old] [/] cable")})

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


# --- the pipelines ----------------------------------------------------------------------------------------------------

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
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID),
                    "shelf": inventory.Board("shelf", "esp32c6-usb", ESP2.serial)})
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


# --- the pipelines: d, R, the question, the details -----------------------------------------------------------------

def test_d_shows_what_a_pipeline_would_run_and_its_problems(open_ctx, pipelines, monkeypatch):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "watch")
        await pilot.press("d")
        tab = await ended(pilot, app)
        assert tab.title_text == "dry run: pipeline watch" and tab.state == "ok"
        assert any("desk  /dev/ttyACM0" in line for line in tab.lines())
        monkeypatch.setattr(usb, "scan", lambda: [])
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


def test_big_r_on_a_pipeline_asks_for_its_tag_and_auto_archive_and_esc_runs_nothing(open_ctx, pipelines):
    async def scenario(app, pilot):
        await to_pipelines(app, pilot, "good")
        await pilot.press("R")
        await until(pilot, lambda: isinstance(app.screen, PipelineOptionsScreen))
        assert app.screen.query("#tag") and app.screen.query("#auto_archive")
        await pilot.press("escape")
        await until(pilot, lambda: len(app.screen_stack) == 1)
        assert not app.outputs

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
