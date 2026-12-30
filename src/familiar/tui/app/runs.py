# SPDX-License-Identifier: Apache-2.0
"""The runs, for FamiliarApp: a command, a script, a pipeline (a run, a dry run, with options), the monitor; stop,
quit."""

import shlex
from pathlib import Path

from ... import actions
from ...project import fill
from ...common import runner
from ...common.errors import FamiliarError
from ..dialogs.common import OptionsScreen, PipelineOptionsScreen
from ..panels import BoardsPanel, Panel, is_port, script_path
from ..ui import ConfirmScreen


class Runs:
    """A part of FamiliarApp: self is the app."""

    # --- runs of a script and of a pipeline --------------------------------------------------------------------------

    def _script(self):
        """The row of the highlighted script, or None (and it is told)."""
        row = self.scripts.get(script_path(self.query_one("#scripts", Panel).current()))
        if row is None:
            self.notify("no script to run", severity="warning")
        return row

    def _script_name(self, row):
        """The name of a script for the user: with its folder when there are several."""
        several = len({r["folder"] for r in self.scripts.values()}) > 1
        return f"{row['folder']}/{row['name']}" if several else row["name"]

    def _script_options(self, row):
        """R on a script: its options in a dialog (with those of its last time), then Run or Dry run."""
        def answered(answer):
            if answer is not None:
                self.last_options["script", row["path"]] = answer["fields"]
                self._run_script(row, answer["how"] == "dry", answer["extra"], answer["save"], answer["duration"],
                                 answer["duration_text"])

        self.push_screen(OptionsScreen(f"run script {self._script_name(row)} with options", self._save_folder(),
                                       self.last_options.get(("script", row["path"])), args=True, script=True),
                         answered)

    def _run_script(self, row, dry, extra=None, save=None, duration=None, duration_text=None):
        """Run (or dry run) a script; the rest as in _start."""
        name = self._script_name(row)
        title = f"script {name}" + (f" -- {shlex.join(extra)}" if extra else "")

        def action(ctx):
            planned = actions.act_script.plan(ctx, f"{row['folder']}/{row['name']}", extra)
            if dry:
                return self._dry_output(ctx, title, planned.cwd, [planned.step], f"script {name}")
            return self._run_output(ctx, title, planned.path.name,
                                 lambda: actions.act_script.run(ctx, planned, save, duration, duration_text),
                                 group=f"script {name}")

        self.work(f"{'dry run ' if dry else ''}script {name}", action, self._run_ended)

    def _run_pipeline(self, dry, tag=None, auto_archive=False):
        """Run the highlighted pipeline in a tab of its own: a tile with the course of it all, and one more for each
        board or lane that works at once with others (part_output). A dry run is a tile in Main, as of a command.
        tag, auto_archive: as --tag and --auto-archive (R); the warnings of the tag are said, as there."""
        name = self.query_one("#pipelines", Panel).current()
        if name is None:
            self.notify("no pipeline to run", severity="warning")
            return
        title = f"pipeline {name}"
        shown = title + (f" · tag {tag}" if tag else "") + (" · auto-archive" if auto_archive else "")

        def action(ctx):
            planned = actions.act_pipeline.planning.plan(ctx, name)
            if dry:
                for warning in actions.act_pipeline.execution.check_tag(tag):
                    ctx.ui.notice(warning)
                data = actions.act_pipeline.planning.dry_run(ctx, planned)
                out = self.from_thread(self._new_output, ctx.ui, f"dry run: {shown}", None, title)
                for line in actions.act_pipeline.planning.lines(data):
                    out.line(line)
                return out, "error" if data["problems"] else "ok"

            def run():
                result = actions.act_pipeline.execution.run(ctx, planned, tag=tag, auto_archive=auto_archive)
                for line in actions.act_pipeline.execution.summary(result):
                    ctx.ui.output.line(line)
                return runner.Result(result["status"])

            return self._run_output(ctx, shown, title, run, title)

        self.work(f"{'dry run ' if dry else ''}{title}", action, self._run_ended, here="pipeline")

    # --- runs of a command, the monitor ------------------------------------------------------------------------------

    def _highlighted(self):
        """(command, variant, board, port, for_board) as highlighted; the board only for a command that works on
        one; for_board: for one that keeps its build and works on no board, the highlighted board of the collection
        the build is for (familiar run --for), or None."""
        command = self.query_one("#commands", Panel).current()
        if command is None:
            return None
        variant = self.query_one("#variants", Panel).current()
        board = port = for_board = None
        found, boards = self.ctx.project.commands[command], self.query_one(BoardsPanel)
        key = boards.board()
        if found.board:
            board, port = (None, key) if is_port(key) else (key, None)
        elif actions.act_archive.keeps(found):
            for_board = next((r["board"] for r in boards.read if r["board"] and r["board"] == key), None)
        return command, variant, board, port, for_board

    def _start(self, dry, extra=None, save=None, duration=None, duration_text=None, tag=None):
        """Run (or dry run) what is highlighted; extra: the arguments after -- (None: there was no --); save,
        duration: as --save and --duration (a dry run runs nothing, so it saves nothing); tag: as --tag."""
        found = self._highlighted()
        if found is None:
            self.notify("no command to run", severity="warning")
            return
        command, variant, board, port, for_board = found
        name = " ".join(x for x in ("dry run" if dry else "run", command, variant) if x)
        if board or port:
            name += f" on {board or port}"
        if for_board:
            name += f" for {for_board}"

        def action(ctx):
            planned = actions.act_run.plan(ctx, command, variant, board, None, port, extra, tag=tag,
                                           for_board=for_board)
            title = planned.label + (f" -- {shlex.join(extra)}".rstrip() if extra is not None else "")
            title += f" · {planned.target.describe()}" if planned.target else ""
            title += f" · for {for_board}" if for_board else ""
            title += f" · tag {tag}" if tag else ""
            if dry:
                data = actions.act_run.dry_run(ctx, planned)
                for warning in data["warnings"]:
                    ctx.ui.notice(warning)
                where = f" (board: {data['board']})" if data["board"] else ""
                where += f" (for: {data['for']})" if data["for"] else ""
                return self._dry_output(ctx, title, data["workdir"] + where, data["steps"], planned.label)
            return self._run_output(ctx, title, planned.label,
                                 lambda: actions.act_run.run(ctx, planned, save, duration, duration_text),
                                 group=planned.label)

        self.work(name, action, self._run_ended, here=command)

    def _dry_output(self, ctx, title, where, steps, group=None):
        """What would run, in a new tile (group: see _new_output); (its TabOutput, state). From the worker of the
        action."""
        out = self.from_thread(self._new_output, ctx.ui, f"dry run: {title}", None, group)
        for line in [f"in {where}:"] + [f"  {fill.show(step)}" for step in steps]:
            out.line(line)
        return out, "ok"

    def _run_output(self, ctx, title, label, run, tab_name=None, group=None):
        """run() (it gives a runner.Result) with its output in a new tile (tab_name, group: see _new_output); (its
        TabOutput, state). From the worker."""
        out = self.from_thread(self._new_output, ctx.ui, title, tab_name, group)
        try:
            result = run()
        except FamiliarError as e:
            out.note(f"familiar: {e}")
            self.from_thread(self.mark_output, out.output, "error")
            raise
        if result.status == "ok":
            out.note(f"familiar: {label}: done")
        return out, result.status

    def _run_ended(self, result):
        out, state = result
        self.mark_output(out.output, state)
        self.refresh_panels()  # what is built now

    def action_run(self):
        self._run_shown(dry=False)

    def action_dry_run(self):
        self._run_shown(dry=True)

    def _run_shown(self, dry):
        """r, d: the highlighted row of the panel shown, a command, a script or a pipeline."""
        if self.side == "commands":
            self._start(dry)
        elif self.side == "pipelines":
            self._run_pipeline(dry)
        else:
            row = self._script()
            if row is not None:
                self._run_script(row, dry)

    def _save_folder(self):
        """Where a save without a file goes, with ~ for the home folder."""
        folder, home = str(actions.act_running.save_folder(self.ctx)), str(Path.home())
        return "~" + folder[len(home):] if folder.startswith(home + "/") else folder

    def action_run_options(self):
        """R: the options of a run in a dialog (with those of the last time of the command, the script or the
        pipeline), then Run or Dry run."""
        if self.side == "pipelines":
            self._pipeline_options()
            return
        if self.side == "scripts":
            row = self._script()
            if row is not None:
                self._script_options(row)
            return
        found = self._highlighted()
        if found is None:
            self.notify("no command to run", severity="warning")
            return
        command = found[0]
        takes = self.ctx.project.commands[command].args
        keeps = actions.act_archive.keeps(self.ctx.project.commands[command])

        def chosen(answer):
            if answer is not None:
                self.last_options["run", command] = answer["fields"]
                self._start(answer["how"] == "dry", answer["extra"], answer["save"], answer["duration"],
                            answer["duration_text"], answer["tag"])

        self.push_screen(OptionsScreen(f"run {command} with options", self._save_folder(),
                                       self.last_options.get(("run", command)), takes, keeps=keeps), chosen)

    def _pipeline_options(self):
        """R on a pipeline: its tag and auto-archive, then Run or Dry run."""
        name = self.query_one("#pipelines", Panel).current()
        if name is None:
            self.notify("no pipeline to run", severity="warning")
            return

        def chosen(answer):
            if answer is not None:
                self.last_options["pipeline", name] = answer["fields"]
                self._run_pipeline(answer["how"] == "dry", answer["tag"], answer["auto_archive"])

        self.push_screen(PipelineOptionsScreen(f"run pipeline {name} with options",
                                               self.last_options.get(("pipeline", name))), chosen)

    def _monitored(self):
        """(board, port, what it is called) of the highlighted row: a board, with the port set for its monitor (port
        None), or one port of it. None, and the user is told why, when there is nothing to monitor."""
        panel = self.query_one(BoardsPanel)
        key = panel.board()
        if key is None:
            self.notify("no board to monitor", severity="warning")
            return None
        board, port = (None, key) if is_port(key) else (key, None)
        is_part, part = panel.part()
        if not is_part:
            return board, port, key
        if part is None:
            self.notify(f"this part of {key} is not connected", severity="warning")
            return None
        return board, part["port"], f"{board} {part['interface']}" if board and part["interface"] else part["port"]

    def _monitor(self, which, reset, save=None, duration=None, duration_text=None):
        """The monitor of which (_monitored); save, duration: as --save and --duration. It always connects again
        when the board comes back ([monitor] reconnect: how long it waits), and after another action on the board."""
        if which is None:
            return
        board, port, name = which

        def action(ctx):
            out = self.from_thread(self._new_output, ctx.ui, f"monitor {name}")
            try:
                status = actions.act_monitor.watch(ctx, board, None, port, reset=reset, save=save, duration=duration,
                                                   duration_text=duration_text, reconnect="")
            except FamiliarError as e:
                out.note(f"familiar: {e}")
                self.from_thread(self.mark_output, out.output, "error")
                raise
            finally:
                out.close()
            if status == "interrupted":
                out.note(f"familiar: monitor ended ({ctx.ui.stop_key})")
            return out, status

        def done(result):
            out, state = result
            self.mark_output(out.output, state)

        self.work(f"monitor {name}", action, done, here="monitor", yields=True)

    def action_monitor(self):
        self._monitor(self._monitored(), reset=False)

    def action_monitor_reset(self):
        self._monitor(self._monitored(), reset=True)

    def action_monitor_options(self):
        """o: the options of a monitor in a dialog (with those of the last time of the board), then the monitor."""
        which = self._monitored()
        if which is None:
            return
        name = which[2]

        def chosen(answer):
            if answer is not None:
                self.last_options["monitor", name] = answer["fields"]
                self._monitor(which, answer["reset"], answer["save"], answer["duration"], answer["duration_text"])

        self.push_screen(OptionsScreen(f"monitor {name} with options", self._save_folder(),
                                       self.last_options.get(("monitor", name)), monitor=True), chosen)

    # --- stop, quit --------------------------------------------------------------------------------------------------

    def action_stop(self):
        output = self.selected
        if output is None or not output.active:
            self.notify("nothing runs in the tile chosen", severity="warning")
            return
        output.ui.stop.set()
        self.notify(f"stopping {output.ui.name}")

    async def action_quit(self):
        """q, Quit in the menu, Ctrl+Q: asks first while something runs, or while a tile or a view in a tab is open
        (what it shows goes with familiar); No has the focus."""
        names = [ui.name for ui in self.running]
        tiles, views = self.outputs, self.views_open()
        if not names and not tiles and not views:
            self.exit()
            return

        def answered(yes):
            if yes:
                for ui in self.running:
                    ui.stop.set()
                self.exit()

        if len(names) == 1:
            question = f"{names[0]} is running. Stop it and quit?"
        elif names:
            question = f"{len(names)} actions are running ({', '.join(names)}). Stop them and quit?"
        elif tiles:
            shown = [tab for tab in self.tabs if tab.outputs]
            more = f", and {len(views)} view(s) in a tab" if views else ""
            question = (f"{len(tiles)} tile(s) open in {len(shown)} tab(s){more}: what they show goes when familiar "
                        "closes (only a save keeps it). Quit?")
        else:
            question = f"{len(views)} view(s) open in a tab ({', '.join(t.name for t in views)}). Quit?"
        self.push_screen(ConfirmScreen(question), answered)
