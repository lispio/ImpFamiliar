# SPDX-License-Identifier: Apache-2.0
"""The builds and the runs of the pipelines kept in the archive, for FamiliarApp: the panel Builds under the boards
(All | Single | Pipelines, B), their window (b, the menu Project), what one of them holds, the end of its logs; a
copy to the archive (a) and a removal (Delete) of the marked ones (Space), the tag (t) of a build and its flash (f),
from the panel and from the window (or the tab of the view Builds)."""

from textual.markup import escape

from ... import actions
from ...common.errors import FamiliarError
from ...config import profiles
from ..dialogs import builds
from ..panels import BoardsPanel, Panel, is_port
from ..ui import ChooseScreen


class Builds:
    """A part of FamiliarApp: self is the app."""

    # --- the panel Builds --------------------------------------------------------------------------------------------

    def read_builds(self):
        """Read the builds of current again (F5, the end of a run); fill_builds shows them."""
        self.board_builds = {}  # board -> the IDs of its builds, from its history: read again too
        try:
            self.kept_builds, self.builds_error = actions.act_archive.list_all(self.ctx), None
        except FamiliarError as e:  # no project: the panel of the commands has told it to the log
            self.kept_builds, self.builds_error = [], str(e)

    def fill_builds(self):
        """The panel Builds: All, every build of current; Single and Pipelines, those of the highlighted board of
        the collection (kept by a run on it, kept for it, or flashed on it: its history), every build when none is
        highlighted.
        Read once, filtered here: the cursor goes over the boards quickly."""
        if not self.is_running:  # the app closes
            return
        boards = self.query_one(BoardsPanel)
        key = boards.board()
        board = next((r["board"] for r in boards.read if r["board"] and r["board"] == key), None)
        self._title_builds(board)
        own = self.kept_builds
        if board is not None:
            if board not in self.board_builds:
                self.board_builds[board] = actions.act_history.builds_of(self.ctx, board)
            own = [r for r in self.kept_builds if r["id"] in self.board_builds[board]]
        for tab in builds.PANEL_TABS:
            panel = self.query_one(f"#builds-{tab}", Panel)
            found = builds.panel_rows(self.kept_builds if tab == "all" else own, tab, self.marked_builds)
            panel.show(found, self.builds_error or ("" if found else builds.panel_note(tab, board)))

    def _title_builds(self, board):
        """All | Single | Pipelines as the title of each, the one shown marked; Single and Pipelines end with the
        board they show (nothing when they show every build)."""
        words = " | ".join(f"[{'bold reverse ' if which == self.builds_side else ''}@click=app.show_builds('{which}')]"
                           f"{which.title()}[/]" for which in builds.PANEL_TABS)
        for tab in builds.PANEL_TABS:
            end = f" ── {escape(board)}" if board and tab != "all" else ""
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

    def action_mark_build(self):
        """Space in the panel Builds: mark the highlighted build, or take its mark away (in every tab)."""
        key = self.query_one(f"#builds-{self.builds_side}", Panel).current()
        if key is not None:
            self.marked_builds ^= {key}
            self.fill_builds()

    def _panel_chosen(self):
        """The marked builds of the panel; none: the highlighted one."""
        marked = [r for r in self.kept_builds if str(r["path"]) in self.marked_builds]
        key = self.query_one(f"#builds-{self.builds_side}", Panel).current()
        return marked or [r for r in self.kept_builds if str(r["path"]) == key]

    def action_copy_builds(self):
        self._act_on_builds("copy", "current-builds", self._panel_chosen())

    def action_remove_builds(self):
        self._act_on_builds("remove", "current-builds", self._panel_chosen())

    def _panel_one(self, what):
        """t or f in the panel Builds: the highlighted build only, as in the window."""
        key = self.query_one(f"#builds-{self.builds_side}", Panel).current()
        if self.marked_builds:
            self.notify(builds.ONE_ONLY[what])
        self._act_on_builds(what, "current-builds", [r for r in self.kept_builds if str(r["path"]) == key])

    def action_tag_build(self):
        self._panel_one("tag")

    def action_flash_build(self):
        self._panel_one("flash")

    # --- a copy, a removal, a tag and a flash, from the panel and from the window ------------------------------------

    def _act_on_builds(self, what, kind, rows):
        """a ("copy") or Delete ("remove") on rows of a tab of the window (kind), or of the panel (current-builds); t
        ("tag") and f ("flash") on the one row given."""
        if not rows:
            self.notify("no build is highlighted", severity="warning")
            return
        if what == "tag":
            self._tag_build(kind, rows[0])
            return
        if what == "flash":
            self._flash_build(kind, rows[0])
            return
        idents = [r["id"] for r in rows]
        archived = kind.startswith("archive")
        if what == "remove":
            self._remove_builds(idents, archived)
        elif archived:
            self.notify("in the archive already: a copies from current to the archive", severity="warning")
        else:
            self._copy_builds(idents)

    def _copy_builds(self, idents):
        """familiar archive add: those in the archive already are said and left out; a copy that is not the file
        kept asks first."""
        def action(ctx):
            rows = actions.act_archive.plan_add(ctx, idents)
            return actions.act_archive.add(ctx, rows) if rows else []

        def done(rows):
            self._builds_changed(self._said(rows, "copied {} to the archive") if rows else "nothing to copy")

        self.work("archive add", action, done)

    def _remove_builds(self, idents, archived):
        """familiar archive remove, after the question with the list, its size and the warnings; in current, when one
        is not in the archive, Copy to the archive first: then nothing is removed if a copy fails."""
        where = actions.act_archive.part_text(archived)

        def asked(rows):
            details = actions.act_archive.build_lines(rows) + actions.act_archive.remove_warnings(rows, archived)
            copy = not archived and any(r["last_copy"] for r in rows)
            screen = builds.RemoveScreen(actions.act_archive.remove_question(rows, archived), details,
                                         "archive remove", copy)
            self.push_screen(screen, lambda answer: answered(rows, answer))

        def answered(rows, answer):
            if answer == "copy":
                self.work("archive remove", lambda ctx: actions.act_archive.copy_and_remove(ctx, rows),
                          lambda done: self._builds_changed(
                              self._said(done, "copied to the archive, then removed {} from current")))
            elif answer == "remove":
                self.work("archive remove", lambda ctx: actions.act_archive.remove(ctx, rows, archived, yes=True),
                          lambda done: self._builds_changed(self._said(done, "removed {} from " + where)))
            else:
                self.ctx.log.info("not done: archive remove (the user said no)")

        self.work("archive remove", lambda ctx: actions.act_archive.plan_remove(ctx, idents, archived), asked)

    def _tag_build(self, kind, row):
        """familiar archive tag: the tag asked for in a dialog, with the one the build has; its warnings said, not
        asked about. A run gets its tag when it runs: plan_tag says so, before any dialog."""
        def action(ctx, tag):
            rows, warnings = actions.act_archive.plan_tag(ctx, row["id"], tag)
            for warning in warnings:
                ctx.ui.notice(warning)
            if rows:
                actions.act_archive.tag(ctx, rows, tag)
            return rows

        def answered(tag):
            if tag is not None:
                self.work("archive tag", lambda ctx: action(ctx, tag),
                          lambda rows: rows and self._builds_changed(actions.act_archive.tag_text(rows, tag, True)))

        if kind.endswith("runs"):
            self.work("archive tag", lambda ctx: actions.act_archive.plan_tag(ctx, row["id"], None), lambda _: None)
            return
        self.push_screen(builds.TagScreen(row["id"], row["tag"] or ""), answered)

    def _flash_build(self, kind, row):
        """familiar archive flash ID COMMAND: the command of those that can flash the build (asked when several can),
        on the highlighted board, as r runs one; the window Builds closes, the output is in a tile of Main (or of
        its tab, with the outputs in tabs)."""
        if kind.endswith("runs"):
            self.notify("f flashes a build: choose one of the builds of the run", severity="warning")
            return

        def found(names):
            if not names:
                self.notify(f"no command can flash build {row['id']}: it needs needs = \"...\" and {{file}} in its "
                            "steps, and the build a copy of that file (familiar archive info)", severity="warning")
            elif len(names) == 1:
                self._flash_with(row, names[0])
            else:  # one that does not fit the board or the build: with why, it may be chosen all the same
                why = [self.command_unfit(name, row.get("variant")) for name in names]
                options = [f"{name}  ({reason})" if reason else name for name, reason in zip(names, why)]
                self.push_screen(ChooseScreen(f"Flash {row['id']} with", options),
                                 lambda index: None if index is None else self._flash_with(row, names[index]))

        self.work("archive flash", lambda ctx: actions.act_archive.flash_commands(ctx, row["path"]), found)

    def _flash_with(self, row, command):
        """The build flashed with the command: the same questions first as with archive flash. The window Builds
        closes; from the tab Builds, Main is shown."""
        while isinstance(self.screen, builds.BuildsScreen):
            self.pop_screen()
        if isinstance(self.tab.view, builds.BuildsView):
            self.call_later(self._show_tab, self.tabs[0])
        board = port = None
        if self.ctx.project.commands[command].board:
            key = self.query_one(BoardsPanel).board()
            board, port = (None, key) if is_port(key) else (key, None)
        name = f"flash {row['id']} with {command}" + (f" on {board or port}" if board or port else "")

        def action(ctx):
            kept = actions.act_archive.choose(ctx, row["id"], command, row["variant"])
            planned = actions.act_run.plan(ctx, command, board_name=board, port=port, build=kept)
            title = f"{planned.label} · build {kept.id}"
            title += f" · {planned.target.describe()}" if planned.target else ""
            return self._run_output(ctx, title, planned.label, lambda: actions.act_run.run(ctx, planned),
                                    group=planned.label)

        self.work(name, action, self._run_ended, here=command)

    def _said(self, rows, text):
        """text, {} in it: how many, then their size, as the command line says it: "copied 2 build(s) to the archive,
        0.4 MiB"."""
        total = actions.act_output.mib(sum(r["size"] for r in rows))
        return f"{text.format(actions.act_archive.count_text(rows))}, {total}"

    def _builds_changed(self, text):
        """After a copy, a removal or a tag: the marks go, the panel and the view Builds (its window or its tab) are
        read again."""
        self.marked_builds = set()
        self.notify(text)
        self.refresh_panels()
        view = self._builds_view()
        if view is not None:
            try:
                view.reload(self._builds_data(self.ctx))
            except FamiliarError as e:
                self._tell("builds", e)

    def _builds_view(self):
        """The view Builds open now, in its window or in its tab, or None."""
        found = next((t.view for t in self.tabs if isinstance(t.view, builds.BuildsView)), None)
        screen = next((s for s in self.screen_stack if isinstance(s, builds.BuildsScreen)), None)
        return found or (screen.view_widget if screen is not None else None)

    # --- the window Builds -------------------------------------------------------------------------------------------

    def _builds_data(self, ctx):
        """familiar archive list, and with --runs, of current and of the archive: {kind: rows}; space: what they take
        and the free space of the disk (actions.act_archive.space)."""
        return {"current-builds": actions.act_archive.list_all(ctx),
                "current-runs": actions.act_archive.list_runs(ctx),
                "archive-builds": actions.act_archive.list_all(ctx, archived=True),
                "archive-runs": actions.act_archive.list_runs(ctx, archived=True),
                "space": actions.act_archive.space(ctx)}

    async def action_builds(self):
        """The builds and the runs of current and of the archive, a tab each; in a window, or in a tab of its own
        ([tui] views_in_tab)."""
        ctx = self.ctx
        try:
            data = self._builds_data(ctx)
        except FamiliarError as e:
            self._tell("builds", e)
            return
        boards = {}
        for board, role in profiles.roles(ctx.profile).items():
            boards.setdefault(role, []).append(board)
        title = f"builds of {actions.act_history.project_name(ctx)}"

        def view():
            return builds.BuildsView(title, data, boards, self._build_opened, self._act_on_builds)

        await self.open_view("builds", view(), lambda: builds.BuildsScreen(view()))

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
