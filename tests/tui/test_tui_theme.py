# SPDX-License-Identifier: Apache-2.0
"""The TUI: the colour theme. The palette (Ctrl+P), Change theme and the themes are of Textual; familiar only keeps
the name of the one chosen, in [tui] theme, when the TUI closes. Needs [tui]."""

import asyncio

import pytest

pytest.importorskip("textual")

from familiar.common import paths  # noqa: E402
from familiar.tui.app.application import FamiliarApp  # noqa: E402
from familiar.utils import context  # noqa: E402


def user_config(text):
    path = paths.config_dir() / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[familiar]\nformat = "v1"\n' + text)
    return path


def opened(ctx, change=None):
    """Open the app for ctx, choose the theme change (None: none), close it and keep the theme, as familiar tui does:
    (the app, what keep_theme said, the notifications)."""
    app, notified = FamiliarApp(ctx), []
    notify = app.notify
    app.notify = lambda message, **kwargs: notified.append(message) or notify(message, **kwargs)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            if change:
                app.theme = change
                await pilot.pause()

    asyncio.run(go())
    return app, app.keep_theme(), notified


def test_the_theme_of_the_user_configuration_is_the_one_it_starts_with(open_ctx):
    user_config('[tui]\ntheme = "nord"\n')
    app, problem, _ = opened(open_ctx())
    assert app.started_theme == "nord" and problem is None


def test_a_theme_chosen_is_kept_when_it_closes_and_the_default_takes_the_key_away(open_ctx):
    path = user_config('[tui]\nboards_refresh = "1m"  # mine\n')
    opened(open_ctx(), "nord")
    assert context.user_file().read_text().count('theme = "nord"') == 1 and "# mine" in path.read_text()
    assert opened(open_ctx())[0].started_theme == "nord"  # the next time
    opened(open_ctx(), "textual-dark")
    assert "theme" not in path.read_text()


def test_the_same_theme_writes_nothing(open_ctx):
    path = user_config('[tui]\ntheme = "nord"\n')
    before = path.read_text()
    opened(open_ctx())
    assert path.read_text() == before


def test_a_theme_this_textual_does_not_have_is_told_and_the_default_one_is_used(open_ctx):
    path = user_config('[tui]\ntheme = "no-such-theme"\n')
    app, problem, notified = opened(open_ctx())
    assert app.started_theme == "textual-dark" and problem is None
    assert "[tui] theme 'no-such-theme' is not a theme of this Textual: the default one" in notified
    assert 'theme = "no-such-theme"' in path.read_text()  # nothing chosen: the file stays as you wrote it
