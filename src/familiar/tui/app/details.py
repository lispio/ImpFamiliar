# SPDX-License-Identifier: Apache-2.0
"""The details of what is highlighted, for FamiliarApp: Enter, a double click; the history."""

from ... import actions
from ...common.errors import FamiliarError
from ..dialogs.board import (BoardScreen, ExtraRolesScreen, NoteScreen, RenameScreen, RoleScreen, ToolsScreen,
                             board_sections, history_parts, history_screen)
from ..info import ActionsScreen, InfoScreen
from ..view import InfoView
from ..panels import BoardsPanel, Panel, board_key, command_sections, is_port, script_details, script_path
from ..pipeline import pipeline_sections


class Details:
    """A part of FamiliarApp: self is the app."""

    # --- the details of what is highlighted: Enter, a double click; the history --------------------------------------

    def on_panel_opened(self, event):
        if event.panel.id == "boards":
            self.show_board(board_key(event.key))
        elif event.panel.id == "commands":
            self.show_command(event.key)
        elif event.panel.id == "scripts":
            self.show_script(script_path(event.key))
        elif event.panel.id.startswith("builds-"):
            self.open_build(event.key)
        elif event.panel.id in ("pipelines", "steps"):  # a step: the pipeline it is of
            self.show_pipeline(self.query_one("#pipelines", Panel).current())

    def show_pipeline(self, name):
        """What the steps of the pipeline run, and its history in this project."""
        try:
            data = actions.act_pipeline.listing.details(self.ctx, name)
            runs = actions.act_pipeline_history.show(self.ctx, name, last=None)
        except FamiliarError as e:
            self._tell("pipeline details", e)
            return
        buttons = [("edit", "Edit"), ("remove", "Remove")]
        self.push_screen(ActionsScreen(f"pipeline {name}", pipeline_sections(data, runs), buttons, tabs=True),
                         lambda chosen: self._entry_chosen("pipeline", name, chosen))

    def show_script(self, path):
        row = self.scripts[path]
        try:
            planned = actions.act_script.plan(self.ctx, f"{row['folder']}/{row['name']}")
        except FamiliarError as e:  # e.g. not executable
            self._tell("script details", e)
            return
        self.push_screen(InfoScreen(f"script {self._script_name(row)}", script_details(row, planned)))

    def show_command(self, name):
        """What the command runs and where the paths it uses are (its scripts, its builds)."""
        try:
            data = actions.act_run.command(self.ctx, name)
        except FamiliarError as e:
            self._tell("command details", e)
            return
        buttons = [("edit", "Edit"), ("remove", "Remove")]
        self.push_screen(ActionsScreen(f"command {name}", command_sections(data, self.command_unfit(name)), buttons),
                         lambda chosen: self._entry_chosen("command", name, chosen))

    def _entry_chosen(self, kind, name, chosen):
        """Edit or Remove in the details of a command or a pipeline."""
        if chosen in ("edit", "remove"):
            getattr(self, f"action_{kind}_{chosen}")(name)

    def show_board(self, key):
        """The details of the board key (a name, or the port of an unknown board), with the buttons of what can be done
        with it: more for a board of the collection; Add board and Link with a board for an unknown one."""
        try:
            data = actions.act_board.details(self.ctx, key)
        except FamiliarError as e:
            self._tell("board details", e)
            return
        name = data["board"]

        def answered(choice):
            if choice == "edit":
                self.push_screen(NoteScreen(name, data["note"] or ""), lambda text: self._save_note(name, text))
            elif choice == "tools":
                self.push_screen(ToolsScreen(name, data["tools"]), lambda text: self._save_tools(name, text))
            elif choice == "role":
                self.push_screen(RoleScreen(name, self._roles(), data["role"]), lambda role: self._set_role(name, role))
            elif choice == "extra":
                if not [r for r in self._roles() if r != data["role"]]:
                    self.notify("no other roles defined: add one first (Roles, Add a role)", severity="warning")
                    return
                self.push_screen(ExtraRolesScreen(name, self._roles(), data["role"], data["extra_roles"]),
                                 lambda chosen: self._set_extra_roles(name, data["extra_roles"], chosen))
            elif choice == "add":
                self._add_board(data["port"])
            elif choice == "link":
                self._link_device(data["port"])
            elif choice == "ports":
                self._board_ports(data)
            elif choice == "command":
                self.action_command_create("flash", data["role"])
            elif choice == "rename":
                self.push_screen(RenameScreen(name), lambda new: self._rename_board(name, new))
            elif choice == "remove":
                self._remove_board(name)

        def reveal():
            try:
                shown = actions.act_board.details(self.ctx, key, show_id=True)
            except FamiliarError as e:
                self._tell("board id", e)
                return None
            return board_sections(shown)

        title = f"board {name}" if name else f"board on {data['port']}"
        can_show = data["has_id"] and data["id"] is None
        if name:
            buttons = [("role", "Set role")] + ([("extra", "Extra roles")] if data["role"] else []) + [
                ("edit", "Edit note"), ("tools", "Tools"), ("rename", "Rename"), ("remove", "Remove")]
            if len(data["ports"]) > 1 or data["links"]:
                buttons.append(("ports", "Ports"))
            if self.ctx.project:
                buttons.append(("command", "New command"))
        else:
            buttons = ([("add", "Add board")] if data["types"] else []) + (
                [("link", "Link with a board")] if data["ports"] else [])
        self.push_screen(BoardScreen(title, board_sections(data), buttons,
                                     reveal if can_show else None, (lambda: self._history(name)) if name else None),
                         answered)

    def action_board_history(self):
        key = self.query_one(BoardsPanel).board()
        if key is None or is_port(key):
            self.notify("only a board of your collection has a history", severity="warning")
            return
        self._history(key)

    def action_history(self):
        """familiar board history, of every board, and familiar pipeline history, of this project."""
        self._history(None)

    def _history(self, name):
        """The history, in a window, or in a tab of its own ([tui] views_in_tab; from the window of a board: always a
        window)."""
        try:
            events = actions.act_history.show(self.ctx, name, last=None)
            runs = (actions.act_pipeline_history.show(self.ctx, last=None)
                    if name is None and self.ctx.project is not None else None)
        except FamiliarError as e:
            self._tell("board history", e)
            return
        project = actions.act_history.project_name(self.ctx)
        title, body, end = history_parts(events, project, name, runs)
        self.call_later(self.open_view, "history", InfoView("history", title, body, end, tabs=True),
                        lambda: history_screen(events, project, name, runs))

    def _roles(self):
        """The roles defined, of the project and of the profile, {name: what it means}; empty: any name."""
        return actions.act_role.allowed_roles(self.ctx)
