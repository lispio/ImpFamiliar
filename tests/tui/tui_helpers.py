# SPDX-License-Identifier: Apache-2.0
"""What the TUI tests do again and again: open the app, wait, use the menu, the panels and the dialogs. Needs [tui]:
a test file imports it after pytest.importorskip("textual")."""

import asyncio

from textual.widgets import Button, DataTable

from familiar.common.errors import UsageError
from familiar.tui.app.application import FamiliarApp
from familiar.tui.dialogs.board import BoardScreen
from familiar.tui.dialogs.common import OptionsScreen
from familiar.tui.menu import MENUS, MenuScreen
from familiar.tui.panels import Panel
from familiar.tui.ui import TuiUi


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


def panel(app, name):
    return app.query_one(f"#{name}", Panel)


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


async def open_board(app, pilot, key):
    await highlight(app, pilot, "boards", key)
    panel(app, "boards").query_one(DataTable).focus()
    await pilot.press("enter")
    await until(pilot, lambda: isinstance(app.screen, BoardScreen))
    return app.screen


async def to_pipelines(app, pilot, name):
    app.action_show_panel("pipelines")
    await pilot.pause()
    await highlight(app, pilot, "pipelines", name)
