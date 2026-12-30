# SPDX-License-Identifier: Apache-2.0
"""The builds and the runs of the pipelines kept in the archive, for FamiliarApp: the panel Builds under the boards
(All | Single | Pipelines, B), their window (b, the menu Project), what one of them holds, the end of its logs."""

from textual.markup import escape

from ... import actions
from ...common.errors import FamiliarError
from ...config import profiles
from ..dialogs import builds
from ..panels import BoardsPanel, Panel
from ..ui import ChooseScreen


class Builds:
    """A part of FamiliarApp: self is the app."""

    # --- the panel Builds --------------------------------------------------------------------------------------------

    def read_builds(self):
        """Read the builds of current again (F5, the end of a run); fill_builds shows them."""
        try:
            self.kept_builds, self.builds_error = actions.act_archive.list_all(self.ctx), None
        except FamiliarError as e:  # no project: the panel of the commands has told it to the log
            self.kept_builds, self.builds_error = [], str(e)

    def fill_builds(self):
        """The panel Builds: All, every build of current; Single and Pipelines, those of the role of the highlighted
        board, of every role when it has none or no board is highlighted. Read once, filtered here: the cursor goes
        over the boards quickly."""
        if not self.is_running:  # the app closes
            return
        boards = self.query_one(BoardsPanel)
        key = boards.board()
        role = next((r["role"] for r in boards.read if (r["board"] or r["port"]) == key), None)
        self._title_builds(role)
        of_role = [r for r in self.kept_builds if role is None or r["role"] == role]
        for tab in builds.PANEL_TABS:
            panel = self.query_one(f"#builds-{tab}", Panel)
            found = builds.panel_rows(self.kept_builds if tab == "all" else of_role, tab)
            panel.show(found, self.builds_error or ("" if found else builds.panel_note(tab, role)))

    def _title_builds(self, role):
        """All | Single | Pipelines as the title of each, the one shown marked; Single and Pipelines end with the
        role they show (nothing when they show every role)."""
        words = " | ".join(f"[{'bold reverse ' if which == self.builds_side else ''}@click=app.show_builds('{which}')]"
                           f"{which.title()}[/]" for which in builds.PANEL_TABS)
        for tab in builds.PANEL_TABS:
            end = f" ── {escape(role)}" if role and tab != "all" else ""
            self.query_one(f"#builds-{tab}", Panel).border_title = words + end

    def action_show_builds(self, tab):
        """The tab of the panel Builds: every build, those of their own, those of runs of pipelines."""
        self.builds_side = tab
        for which in builds.PANEL_TABS:
            self.query_one("#left").set_class(which == tab, which)
        self.fill_builds()
        self.query_one(f"#builds-{tab}", Panel).query_one("DataTable").focus()

    def action_next_builds(self):
        tabs = builds.PANEL_TABS
        self.action_show_builds(tabs[(tabs.index(self.builds_side) + 1) % len(tabs)])

    def open_build(self, key):
        """Enter on a row of the panel Builds: what the build holds."""
        row = next((r for r in self.kept_builds if str(r["path"]) == key), None)
        if row is not None:
            self._build_opened("current-builds", row)

    # --- the window Builds -------------------------------------------------------------------------------------------

    def action_builds(self):
        """familiar archive list, and with --runs, of current and of the archive, a tab each."""
        ctx = self.ctx
        try:
            data = {"current-builds": actions.act_archive.list_all(ctx),
                    "current-runs": actions.act_archive.list_runs(ctx),
                    "archive-builds": actions.act_archive.list_all(ctx, archived=True),
                    "archive-runs": actions.act_archive.list_runs(ctx, archived=True)}
        except FamiliarError as e:
            self._tell("builds", e)
            return
        boards = {}
        for board, role in profiles.roles(ctx.profile).items():
            boards.setdefault(role, []).append(board)
        title = f"builds of {actions.act_history.project_name(ctx)}"
        self.push_screen(builds.BuildsScreen(title, data, boards, self._build_opened))

    def _build_opened(self, kind, row):
        """What a build or a run holds, in a window over the list; its button shows a log."""
        found = actions.act_archive.details(row["path"])
        if kind.endswith("builds"):
            self.push_screen(builds.DetailsScreen(f"build {row['id']}", builds.build_sections(row, found),
                                                  "Show the log", lambda: self._show_log(row["path"] / "build.log")))
            return
        steps = builds.run_steps(found)
        logs = [actions.act_archive.step_log(row["path"], step) for step in steps]
        with_log = [(step, log) for step, log in zip(steps, logs) if log is not None]

        def chosen(index):
            if index is not None:
                self._show_log(with_log[index][1])

        def choose():
            if not with_log:
                self.notify("no step of this run has a log", severity="warning")
                return
            self.push_screen(ChooseScreen("Which log?", [f"{step.get('place')}. {log.name}" for step, log in with_log]),
                             chosen)

        self.push_screen(builds.DetailsScreen(f"run {row['id']}", builds.run_sections(row, found, logs),
                                              "Show a log", choose))

    def _show_log(self, path):
        try:
            found, more = actions.act_archive.log_tail(path)
        except FamiliarError as e:
            self.notify(str(e), severity="error", timeout=10)
            return
        self.push_screen(builds.LogScreen(path, found, more))
