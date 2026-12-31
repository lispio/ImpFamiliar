# SPDX-License-Identifier: Apache-2.0
"""The TUI: new entries of the project configuration, a new pipeline and a new command. Needs [tui]."""

import pytest

pytest.importorskip("textual")

from textual.widgets import (Button, Input, OptionList, RadioButton, Select, Static, TabbedContent,  # noqa: E402
                             TextArea)

from familiar import actions  # noqa: E402
from familiar.tui.dialogs.board import NEW_ROLE, NO_ROLE, RoleDefScreen  # noqa: E402

from familiar.tui.dialogs.new_command import FLASH_STOPS, CommandScreen  # noqa: E402
from familiar.tui.dialogs.new_pipeline import PipelineScreen, StepScreen, WhatScreen  # noqa: E402
from familiar.tui.ui import ConfirmScreen  # noqa: E402

from tui_helpers import drive, from_menu, open_board, panel, until  # noqa: E402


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
        assert command.role == "nexus"  # the role of the board, chosen at the start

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


def test_the_role_of_a_new_command_is_one_of_the_project_and_goes_to_the_file(open_ctx, runs):
    async def scenario(app, pilot):
        await new_command(app, pilot)
        choice = app.screen.query_one("#role", Select)
        assert [value for _, value in choice._options] == [NO_ROLE, "nexus", "node"]  # no new one: of the project
        await fill(app, pilot, name="put", role="node")
        app.screen.query_one(TextArea).text = "flash {port}"
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert 'role = "node"' in app.screen.details
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1)
        assert app.ctx.project.commands["put"].role == "node"

    drive(open_ctx(), scenario)


def test_a_new_role_of_a_new_command_is_defined_with_it(open_ctx, runs):
    path = runs / "familiar.toml"
    roles = '[[roles]]\nname = "nexus"\nhelp = "the hub"\n\n[[roles]]\nname = "node"\n'
    assert roles in path.read_text()
    path.write_text(path.read_text().replace(roles, ""))

    async def scenario(app, pilot):
        await new_command(app, pilot)
        await fill(app, pilot, name="put", role=NEW_ROLE)
        app.screen.query_one(TextArea).text = "flash {port}"
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, RoleDefScreen))
        await fill(app, pilot, **{"role-name": "spare", "role-help": "the spare one"})
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        assert app.screen.query_one("#role", Select).value == "spare"
        assert "spare" not in actions.act_role.allowed_roles(app.ctx)  # not yet: only with the command
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1)
        assert actions.act_role.allowed_roles(app.ctx) == {"spare": "the spare one"}
        assert app.ctx.project.commands["put"].role == "spare"

    drive(open_ctx(), scenario)


# --- a command or a pipeline changed or taken away --------------------------------------------------------------------

def test_e_changes_the_highlighted_command_in_its_window(open_ctx, runs):
    path = runs / "familiar.toml"

    async def scenario(app, pilot):
        panel(app, "commands").choose("talk")
        await pilot.press("e")
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        await pilot.pause()
        screen = app.screen
        assert screen.query_one("#name", Input).disabled and screen.query_one("#name", Input).value == "talk"
        assert screen.query_one(TextArea).text == "sh -c 'echo one; echo two'"
        await press_button(app, pilot, "save")  # nothing changed
        assert "'talk' is like that already" in command_error(app)
        await fill(app, pilot, about="says two")
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Change command 'talk' in familiar.toml?"
        assert '+help = "says two"' in app.screen.details
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1 and panel(app, "commands").current() == "talk")
        assert app.ctx.project.commands["talk"].help == "says two"

    drive(open_ctx(), scenario)
    assert 'help = "says two"\nrun = ["sh", "-c", "echo one; echo two"]' in path.read_text()


def test_the_help_of_a_command_is_in_sight_and_tab_gets_there(open_ctx, runs):
    async def scenario(app, pilot):  # the box of the scripts has the same id: its rules must not hide this one
        panel(app, "commands").choose("talk")
        await pilot.press("e")
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        await pilot.pause()
        about = app.screen.query_one("#about", Input)
        assert about.display and about.region.width > 0
        assert app.focused is app.screen.query_one("#group", Input)
        await pilot.press("tab")
        assert app.focused is about

    drive(open_ctx(), scenario)


def test_delete_takes_the_highlighted_command_out_after_a_yes(open_ctx, runs):
    async def scenario(app, pilot):
        panel(app, "commands").choose("bad")
        await pilot.press("delete")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert app.screen.question == "Remove command 'bad' from familiar.toml?"
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1 and "bad" not in app.ctx.project.commands)

    drive(open_ctx(), scenario)


def test_a_pipeline_is_changed_in_its_window_and_taken_out(open_ctx, pipelines):
    async def scenario(app, pilot):
        app.action_show_panel("pipelines")
        app.query_one("#pipelines DataTable").focus()
        panel(app, "pipelines").choose("good")
        await pilot.press("e")
        await until(pilot, lambda: isinstance(app.screen, PipelineScreen) and app.screen.query(OptionList))
        assert step_lines(app)[:1] and app.screen.query_one("#does", Input).value == "two steps [that] work"
        await pilot.press("escape")  # nothing changed: no question
        await until(pilot, lambda: len(app.screen_stack) == 1)
        app.action_pipeline_edit("good")
        await until(pilot, lambda: isinstance(app.screen, PipelineScreen) and app.screen.query(OptionList))
        await fill(app, pilot, does="")
        await press_button(app, pilot, "save")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        assert '-help = "two steps [that] work"' in app.screen.details
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1)
        assert app.ctx.project.pipelines.by_name["good"].help == ""
        app.query_one("#pipelines DataTable").focus()
        panel(app, "pipelines").choose("broken")
        await pilot.press("delete")
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        await pilot.press("y")
        await until(pilot, lambda: len(app.screen_stack) == 1 and "broken" not in app.ctx.project.pipelines.by_name)

    drive(open_ctx(), scenario)


def test_the_buttons_of_a_new_command_are_in_sight_in_a_small_terminal(open_ctx, runs):
    async def scenario(app, pilot):  # 80x24, with the field of a flash
        app.action_command_create("flash")
        await until(pilot, lambda: isinstance(app.screen, CommandScreen))
        await pilot.pause()
        assert all(app.screen.region.contains_region(button.region) for button in app.screen.query(Button))

    drive(open_ctx(), scenario)
