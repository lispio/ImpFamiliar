# SPDX-License-Identifier: Apache-2.0
"""The tabs and their tiles, for FamiliarApp: a new output (in Main, or with [tui] outputs = "tabs" in a tab for each
command), a view in its window or in a tab ([tui] views_in_tab), what is shown, the zoom, what the keys do with a tile
and a tab (close, move, rename)."""

from ... import actions
from ...common.errors import FamiliarError
from ..dialogs.common import TabNameScreen
from ..menu import TopBar
from ..output import Output, TabOutput, Tile
from ..tabs import FAILED, MAX_TABS, Tab
from ..ui import ChooseScreen


class Tabs:
    """A part of FamiliarApp: self is the app."""

    # --- the tabs and their outputs --------------------------------------------------------------------------------

    @property
    def outputs(self):
        """Every Output, of every tab."""
        return [output for tab in self.tabs for output in tab.outputs]

    @property
    def selected(self):
        """The Output of the tile chosen in the tab shown, or None."""
        return self.tab.selected

    async def _new_output(self, ui, title, tab_name=None, group=None):
        """A new Output of the action of ui, chosen in its tab: the one made for tab_name (a new one if there is none),
        or Main; its TabOutput (ui.output too). Its tab is shown, but not over one the user went to meanwhile. With
        the outputs in tabs, one without tab_name goes to the tab of its group (the command and its variant; None:
        the title), and the user stays where they are: its dot says what happens there."""
        self.outputs_made += 1
        output = Output(self.outputs_made, title, ui)
        tab = self.tabs[0]
        own = tab_name is None and self.outputs_in_tabs
        name = tab_name if tab_name is not None else (group or title) if own else None
        if name is not None:
            found = (next((t for t in self.tabs if t.made_for == name and t.view is None), None)
                     or self._new_tab(name, name))
            if found is None and own:
                self.notify("no tab is left (0 to 9): the output is in Main", severity="warning")
            tab = found or tab  # no number left: Main
        tab.outputs.append(output)
        tab.selected = output
        ui.output = TabOutput(self, output)
        away = own and tab is not self.tabs[0]
        if self.tab is tab or (self.tab is self.tabs[0] and not away):
            await self._show_tab(tab)
        self._show_tabs()
        return ui.output

    async def part_output(self, part):
        """The TabOutput of a TuiPart: in the tile its name had in an earlier step of the action, or in a new one in the
        tab where the output of the action is now. The tile chosen stays chosen."""
        action = part.parent.output.output
        output = part.parent.parts.get(part.part_name)
        if output is None or output not in self.outputs:  # the first step, or closed since
            self.outputs_made += 1
            output = part.parent.parts[part.part_name] = Output(
                self.outputs_made, f"{part.part_name} · {action.title_text}", part)
            tab = next((tab for tab in self.tabs if action in tab.outputs), self.tabs[0])
            tab.outputs.append(output)
            if tab is self.tab:
                await self._show_tab(tab)
        self.mark_output(output, "running")
        return TabOutput(self, output)

    def _new_tab(self, name, made_for=None):
        """A new tab with the first free number, or None when there is none left."""
        number = next((n for n in range(MAX_TABS) if n not in [tab.number for tab in self.tabs]), None)
        if number is None:
            return None
        tab = Tab(number, name, made_for)
        self.tabs.append(tab)
        self.tabs.sort(key=lambda tab: tab.number)
        return tab

    async def _show_tab(self, tab):
        """tab on the screen. The tiles of the others are only hidden: every action goes on, its lines too."""
        if tab is not self.tab:
            self.zoomed = False
        self.tab, tab.alert = tab, False
        if tab.view is not None:
            if not tab.view.is_attached:
                await self.query_one("#outputs").mount(tab.view)
        else:
            if not tab.tiles.is_attached:
                await self.query_one("#outputs").mount(tab.tiles)
            await tab.tiles.fill(tab.outputs)
        self._arrange()
        self._show_tabs()

    def _arrange(self):
        """What is on the screen: the tiles of the tab shown, all or the one zoomed; over them the panels, only in
        Main without a zoom."""
        panels, hide = self.query_one("#panels"), self.zoomed or self.tab is not self.tabs[0]
        if hide and panels.display:
            self.before_hide = self.focused
        back = panels.display is False and not hide
        panels.display = not hide
        self.query_one("#outputs").display = bool(self.tab.outputs) or self.tab.view is not None
        for tab in self.tabs:
            tab.tiles.display = tab is self.tab
            if tab.view is not None:
                tab.view.display = tab is self.tab
        self.tab.tiles.alone = self.selected if self.zoomed else None
        self.tab.tiles.place()
        if self.selected is not None:
            self.select_output(self.selected)
            tile = self.tab.tiles.tile(self.selected)
            if hide and tile is not None:
                tile.focus_log()  # the arrows and Page Up scroll it
        if hide and self.tab.view is not None:
            self.tab.view.focus_first()
        if back and self.before_hide is not None and self.before_hide.is_attached:
            self.before_hide.focus()
        self.refresh_bindings()

    # --- a view in its window or in a tab ----------------------------------------------------------------------------

    async def open_view(self, name, view, window):
        """A view (familiar.tui.view) of this name: in a tab of its own when [tui] views_in_tab has it and no window
        is open (a tab would be under it), else window() over the panels. A tab of this view that is open already
        shows it instead of the one of before (its data read again); with no number left: the window."""
        if name not in self.views_in_tab or len(self.screen_stack) > 1:
            self.push_screen(window())
            return
        made_for = f"view {name}"
        tab = next((t for t in self.tabs if t.made_for == made_for), None)
        if tab is None:
            tab = self._new_tab(view.title_text, made_for)
            if tab is None:
                self.notify("no tab is left (0 to 9): it opens in a window", severity="warning")
                self.push_screen(window())
                return
        elif tab.view is not None:
            await tab.view.remove()
        tab.name, tab.view = view.title_text, view
        view.add_class("in-tab")
        await self._show_tab(tab)

    async def close_view(self, view):
        """Close: the window of the view, or its tab (then Main is shown, if it was shown)."""
        tab = next((t for t in self.tabs if t.view is view), None)
        if tab is None:
            view.screen.dismiss(None)
            return
        shown = tab is self.tab
        self.tabs.remove(tab)
        await view.remove()
        if shown:
            await self._show_tab(self.tabs[0])
        else:
            self._show_tabs()

    def keep_view_in_tab(self, name, on):
        """The box "always open in a new tab" of a view: kept in the user configuration ([tui] views_in_tab)."""
        try:
            self.views_in_tab = actions.act_config.set_view_in_tab(self.ctx, name, on, self.views_in_tab)
        except FamiliarError as e:
            self._tell("settings", e)
            return
        self.notify(f"{name}: from now on it opens in a tab of its own (config.toml: [tui] views_in_tab)" if on else
                    f"{name}: from now on it opens in a window")

    def views_open(self):
        """The tabs that show a view."""
        return [tab for tab in self.tabs if tab.view is not None]

    def action_outputs_in_tabs(self):
        """The menu View: a new output in a tab of its own (one for each command), or in Main again; kept in the user
        configuration ([tui] outputs) for the next time too."""
        where = "main" if self.outputs_in_tabs else "tabs"
        try:
            actions.act_config.set_outputs(self.ctx, where)
        except FamiliarError as e:
            self._tell("settings", e)
            return
        self.outputs_in_tabs = where == "tabs"
        self.notify("a new output opens in a tab of its own, one for each command (config.toml: [tui] outputs = "
                    '"tabs")' if self.outputs_in_tabs else "a new output opens in Main again (config.toml: [tui] "
                    "outputs taken away)")

    def _show_tabs(self):
        if not self.is_running:  # the end of an action while the app closes: the bar may be gone
            return
        self.query_one(TopBar).show_tabs(self.tabs, self.tab)

    def mark_output(self, output, state):
        """The state of output now, on its tile and on the dot of its tab."""
        output.state = state
        tab = next((tab for tab in self.tabs if output in tab.outputs), None)
        if tab is None:  # closed meanwhile
            return
        tile = tab.tiles.tile(output)
        if tile is not None:
            tile.border_title = output.mark
        if state in FAILED and tab is not self.tab:
            tab.alert = True
        self._show_tabs()

    def select_output(self, output):
        """The tile of output is the one chosen in the tab shown: s, x, t and z work on it."""
        if output not in self.tab.outputs:  # a focus that comes late, of one closed or of another tab
            return
        self.tab.selected = output
        for tile in self.tab.tiles.query(Tile):
            tile.set_class(tile.output is output, "chosen")
            if tile.output is output:
                tile.scroll_visible()

    async def action_tab(self, number):
        tab = next((tab for tab in self.tabs if tab.number == number), None)
        if tab is not None and tab is not self.tab:
            await self._show_tab(tab)

    def action_zoom(self):
        """The tile chosen in the whole window, or everything as before. Every action goes on, its lines too."""
        if self.selected is None:
            self.notify("no output to zoom", severity="warning")
            return
        self.zoomed = not self.zoomed
        self._arrange()

    # --- what the keys do with a tile and a tab ----------------------------------------------------------------------

    async def action_close_output(self):
        if self.tab.view is not None:  # x on a tab with a view: the view goes, and its tab
            await self.close_view(self.tab.view)
            return
        output = self.selected
        if output is None:
            return
        if output.active:
            self.notify(f"{output.ui.name} is running: stop it first ({output.ui.stop_key})", severity="warning")
            return
        await self._take_out(self.tab, [output])

    async def action_close_ended(self):
        """Close every output of the tab shown that does not run."""
        await self._take_out(self.tab, [output for output in self.tab.outputs if not output.active])

    async def _take_out(self, tab, outputs, then=None):
        """Take outputs out of tab; without outputs left it goes too (Main stays), and then, or Main, is shown."""
        if not outputs:
            return
        shown = tab is self.tab
        if shown:
            self.zoomed = False
        tab.outputs = [output for output in tab.outputs if output not in outputs]
        if tab.selected in outputs:
            tab.selected = tab.outputs[-1] if tab.outputs else None
        if tab.outputs or tab is self.tabs[0]:
            for tile in [tile for tile in tab.tiles.query(Tile) if tile.output in outputs]:
                await tile.remove()
            then = tab
        else:
            self.tabs.remove(tab)
            await tab.tiles.remove()
        await self._show_tab(then or self.tabs[0] if shown else self.tab)

    def action_move_output(self):
        """The tile chosen to another tab, or to a new one; its action goes on, and the user stays in this tab."""
        output, source = self.selected, self.tab
        if output is None:
            self.notify("no output to move", severity="warning")
            return
        others = [tab for tab in self.tabs if tab is not source and tab.view is None]  # a view has no tiles

        async def move(target):
            target.outputs.append(output)
            target.selected = output
            await self._take_out(source, [output], target)
            self.notify(f"{output.title_text}: in the tab {target.title}")

        async def named(name):
            if name is not None:
                await move(self._new_tab(name))

        def ask_name():
            self.push_screen(TabNameScreen("a new tab: its name (empty: only its number)",
                                           [tab.name for tab in self.tabs]), named)

        async def chosen(index):
            if index is None:
                return
            if index < len(others):
                await move(others[index])
            else:
                ask_name()

        if others:
            new = ["+ new tab"] if len(self.tabs) < MAX_TABS else []
            self.push_screen(ChooseScreen(f"Move {output.title_text} to the tab:",
                                          [tab.title for tab in others] + new), chosen)
        else:
            ask_name()

    def action_rename_tab(self):
        tab = self.tab
        if tab is self.tabs[0]:
            self.notify("Main keeps its name: show the tab to rename first", severity="warning")
            return

        def answered(name):
            if name is not None:
                tab.name = name
                self._show_tabs()

        self.push_screen(TabNameScreen(f"a new name for the tab {tab.title}",
                                       [t.name for t in self.tabs if t is not tab], tab.name), answered)
