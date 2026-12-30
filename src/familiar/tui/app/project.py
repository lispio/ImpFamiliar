# SPDX-License-Identifier: Apache-2.0
"""The project and the settings, for FamiliarApp: the project, the library, a new configuration, a new command, a new
pipeline; the profile, the paths, the configuration, the doctor; the outputs of the commands."""

import dataclasses
import re
import shlex
from pathlib import Path

from ... import __version__, actions
from ...project import loading
from ...common import log
from ...common.errors import FamiliarError
from ...config import profiles, reading
from ...utils import context
from ..dialogs import library
from ..dialogs.board import NEW_ROLE
from ..dialogs.common import OutputsScreen, ProfileScreen
from ..dialogs.new_command import CommandScreen
from ..dialogs.new_pipeline import PipelineScreen
from ..dialogs.paths import PathsScreen, PathScreen, path_rows
from ..dialogs.project import NewProjectScreen, ProjectScreen, device_sections, project_sections
from ..info import InfoScreen, Row, Section, tilde
from ..panels import Panel
from ..ui import ChooseScreen, ConfirmScreen, TuiUi


class Project:
    """A part of FamiliarApp: self is the app."""

    # --- the project, the library, a new configuration, a new pipeline -----------------------------------------------

    def action_project(self):
        """familiar project: the card of the project, a tab for each part of it."""
        def opened(name):
            self.push_screen(InfoScreen(f"device {name}", device_sections(actions.act_project.device(self.ctx, name))))

        try:
            data = actions.act_project.show(self.ctx)
        except FamiliarError as e:
            self._tell("project", e)
            return
        notes = None
        if data["notes"]:
            try:
                notes = "\n".join(actions.act_project.text_lines(actions.act_project.notes(self.ctx)))
            except FamiliarError:  # the card has the warning
                pass
        self.push_screen(ProjectScreen(f"project {data['name']}",
                                       project_sections(data, self._role_rows(data["roles"]), notes), opened))

    async def action_library(self):
        """familiar library: the boards and the modules of every project, a tab each; in a window, or in a tab of its
        own ([tui] views_in_tab)."""
        def opened(kind, row):
            if kind == "boards":
                self.push_screen(InfoScreen(f"board {row['name']}", library.board_sections(row)))
            else:
                self.push_screen(InfoScreen(f"module {row['name']}", library.module_sections(row)))

        try:
            data = actions.act_library.show(self.ctx)
        except FamiliarError as e:
            self._tell("library", e)
            return
        await self.open_view("library", library.LibraryView(data, opened),
                             lambda: library.LibraryScreen(library.LibraryView(data, opened)))

    def action_project_create(self):
        """familiar config init; then this TUI uses the new file, or, when it works with another one, the question
        whether to create a profile for it."""
        self._ask_new_project(tilde(self.ctx.cwd))

    def _ask_new_project(self, typed):
        def answered(folder):
            if folder is None:  # Esc, Cancel
                return
            self.ctx.log.info("tui: config init")
            try:
                data = actions.act_config.init(self.ctx, folder)
            except FamiliarError as e:
                self._tell("config init", e)
                self._ask_new_project(folder)  # what was typed is there to correct
                return
            path = Path(data["file"])
            self.notify(f"created: {tilde(path)}")
            if self.ctx.project is None and reading.find_project_file(self.ctx.cwd) == path:
                self._read_again("use the new configuration")
                return
            using = f"works with {tilde(self.ctx.project_path)}" if self.ctx.project_path else "was started elsewhere"
            name = re.sub(r"[^A-Za-z0-9_-]+", "-", path.parent.name).strip("-")
            self.push_screen(
                ConfirmScreen("Create a profile for the new configuration?",
                              (f"created: {tilde(path)}",
                               f"This TUI {using}: a profile of its own opens the new one.")),
                lambda yes: self._ask_profile((name, tilde(path.parent), tilde(path))) if yes else None)

        self.push_screen(NewProjectScreen(typed), answered)

    def action_command_create(self, kind="build", role=None):
        """familiar command create: the command pasted in a window, then what would be written, then a yes; role:
        the one chosen at the start (that of the board, from its details). A new role is defined only with the
        command, after the yes."""
        try:
            proj = actions.act_config.need_project(self.ctx)
        except FamiliarError as e:
            self._tell("command create", e)
            return

        def save(fields, written):
            if fields["role"] == NEW_ROLE:
                self._new_role(screen.add_role)
                return

            def create(yes):
                if not yes:
                    return
                try:
                    meaning = screen.new_roles_chosen.get(fields["role"])
                    if meaning is not None and fields["role"] not in actions.act_role.allowed_roles(self.ctx):
                        actions.act_role.add_role(self.ctx, fields["role"], meaning)
                    data = actions.act_command.create(self.ctx, **fields)
                except FamiliarError as e:
                    self._failed("command create", e)
                    screen.error(str(e))
                    return
                written()
                self.notify(f"command '{data['name']}' added to {tilde(data['file'])}")
                self._reload_project()
                self.action_show_panel("commands")
                self.query_one("#commands", Panel).choose(data["name"])

            try:
                fields["run"] = actions.act_command.read(fields.pop("text"))
                data = actions.act_command.create(self.ctx, **fields, dry_run=True)
            except FamiliarError as e:
                screen.error(str(e))
                return
            first, *entry = actions.act_command.create_lines(data)
            self.push_screen(ConfirmScreen(f"Write it to {Path(data['file']).name}?",
                                           [*(f"warning: {text}" for text in data["warnings"]), tilde(first), *entry]),
                             create)

        own = bool(proj.roles)  # the roles of the project: only those, no new one in the profile
        roles = dict(proj.roles) if own else actions.act_role.allowed_roles(self.ctx)
        screen = CommandScreen(proj.workdir, save, kind, roles, not own, role)
        self.push_screen(screen)

    # --- a command or a pipeline changed or taken away ----------------------------------------------------------------

    def _entry_of(self, panel, what):
        name = self.query_one(f"#{panel}", Panel).current() if self.ctx.project else None
        if name is None:
            self.notify(f"no {what} is highlighted", severity="warning")
        return name

    def action_edit_entry(self):
        """e in the panels Commands and Pipelines."""
        self.action_pipeline_edit() if self.side == "pipelines" else self.action_command_edit()

    def action_remove_entry(self):
        """Delete in the panels Commands and Pipelines."""
        self.action_pipeline_remove() if self.side == "pipelines" else self.action_command_remove()

    def _change(self, kind, name, call, removing=False, screen=None, written=None):
        """call(dry_run=, yes=) of an edit or a remove: what would change shown, with the warnings, and asked; then
        written (the window closes, written()) and the project read again. An error goes to the window (screen) when
        there is one, else to a notification."""
        title = f"{kind} {'remove' if removing else 'edit'}"
        try:
            data = call(dry_run=True)
        except FamiliarError as e:
            screen.error(str(e)) if screen else self._tell(title, e)
            return

        def answered(yes):
            if not yes:
                return
            try:
                call(yes=True)
            except FamiliarError as e:
                self._failed(title, e)
                screen.error(str(e)) if screen else self.notify(str(e), severity="error", timeout=10)
                return
            if written:
                written()
            file = tilde(data["file"])
            self.notify(f"{kind} '{name}' {f'removed from {file}' if removing else f'changed in {file}'}")
            self._reload_project()
            panel = "pipelines" if kind == "pipeline" else "commands"
            self.action_show_panel(panel)
            if not removing:
                self.query_one(f"#{panel}", Panel).choose(name)

        question = (f"Remove {kind} '{name}' from {Path(data['file']).name}?" if removing
                    else f"Change {kind} '{name}' in {Path(data['file']).name}?")
        self.push_screen(ConfirmScreen(question, [*(f"warning: {t}" for t in data["warnings"]), *data["diff"]]),
                         answered)

    def action_command_edit(self, name=None):
        """familiar command edit: the window of New command, filled in with the command; Save shows the change."""
        name = name or self._entry_of("commands", "command")
        if name is None:
            return
        proj = self.ctx.project
        command = proj.commands[name]
        if command.shell or len(command.steps) > 1:
            self.notify(f"command '{name}' has {'a shell' if command.shell else 'several steps'}: change it in "
                        f"{proj.path.name}", severity="warning", timeout=10)
            return

        def save(fields, written):
            if fields["role"] == NEW_ROLE:
                self._new_role(screen.add_role)
                return
            try:
                run = actions.act_command.read(fields["text"])
            except FamiliarError as e:
                screen.error(str(e))
                return
            values = {"run": run, "about": fields["about"], "group": fields["group"] or "",
                      "interrupts": fields["interrupts"] or "", "role": fields["role"] or ""}
            meaning = screen.new_roles_chosen.get(fields["role"])

            def call(**options):
                if options.get("yes") and meaning is not None and \
                        fields["role"] not in actions.act_role.allowed_roles(self.ctx):
                    actions.act_role.add_role(self.ctx, fields["role"], meaning)
                return actions.act_command.edit(self.ctx, name, **values, **options)

            self._change("command", name, call, screen=screen, written=written)

        own = bool(proj.roles)
        roles = dict(proj.roles) if own else actions.act_role.allowed_roles(self.ctx)
        kind = "flash" if command.interrupts else "build" if command.group == "build" else "other"
        entry = {"name": name, "group": command.group or "", "help": command.help,
                 "interrupts": command.interrupts or "", "text": shlex.join(command.steps[0])}
        screen = CommandScreen(proj.workdir, save, kind, roles, not own, command.role, entry)
        self.push_screen(screen)

    def action_command_remove(self, name=None):
        """familiar command remove: what goes, with a warning for a pipeline that runs it, and a question."""
        name = name or self._entry_of("commands", "command")
        if name is not None:
            self._change("command", name, lambda **options: actions.act_command.remove(self.ctx, name, **options),
                         removing=True)

    def action_pipeline_edit(self, name=None):
        """familiar pipeline edit: the window of New pipeline with its steps; Save shows the change."""
        name = name or self._entry_of("pipelines", "pipeline")
        if name is None:
            return
        try:
            choices = actions.act_pipeline.listing.choices(self.ctx)
            entry = actions.act_pipeline.listing.entry(self.ctx, name)
        except FamiliarError as e:
            self._tell("pipeline edit", e)
            return

        def save(_name, about, steps, written):
            self._change("pipeline", name, lambda **options: actions.act_pipeline.listing.edit(
                self.ctx, name, steps, about, **options), screen=screen, written=written)

        screen = PipelineScreen(choices, save, entry)
        self.push_screen(screen)

    def action_pipeline_remove(self, name=None):
        """familiar pipeline remove: what goes, with a warning for another pipeline that runs it, and a question."""
        name = name or self._entry_of("pipelines", "pipeline")
        if name is not None:
            self._change("pipeline", name,
                         lambda **options: actions.act_pipeline.listing.remove(self.ctx, name, **options),
                         removing=True)

    def action_pipeline_create(self):
        """familiar pipeline create: the steps chosen in a window, then what would be written, then a yes."""
        try:
            choices = actions.act_pipeline.listing.choices(self.ctx)
        except FamiliarError as e:
            self._tell("pipeline create", e)
            return

        def save(name, about, steps, written):
            def create(yes):
                if not yes:
                    return
                try:
                    data = actions.act_pipeline.listing.create(self.ctx, name, steps, about, yes=True)
                except FamiliarError as e:
                    self._failed("pipeline create", e)
                    screen.error(str(e))
                    return
                written()
                self.notify(f"pipeline '{name}' added to {tilde(data['file'])}")
                self._reload_project()
                self.action_show_panel("pipelines")
                self.query_one("#pipelines", Panel).choose(name)

            try:
                data = actions.act_pipeline.listing.create(self.ctx, name, steps, about, dry_run=True)
            except FamiliarError as e:
                screen.error(str(e))
                return
            question = f"Write it to {Path(data['file']).name}?"
            if data["new_file"]:
                question = f"Make {Path(data['file']).name} with it, and name the file in {self.ctx.project.path.name}?"
            lines = map(tilde, actions.act_pipeline.listing.create_lines(data))
            self.push_screen(ConfirmScreen(question, lines), create)

        screen = PipelineScreen(choices, save)
        self.push_screen(screen)

    # --- the profile, the paths, the configuration -------------------------------------------------------------------

    def action_about(self):
        self.push_screen(InfoScreen("familiar", (
            "A local, configurable interface over the tools of your lab.", "",
            Row("version", __version__),
            Row("license", "Apache-2.0"),
            Row("source", "https://github.com/lispio/ImpFamiliar"),
        )))

    def action_profile(self):
        ctx = self.ctx
        try:
            data = actions.act_profile.show(ctx)
        except FamiliarError as e:
            self._tell("profile", e)
            return
        self.push_screen(InfoScreen(f"profile {data['name']}", (
            Section("PROFILE", (Row("chosen by", ctx.chosen_by), Row("file", data["file"]),
                                Row("log", log.path_of(ctx.profile)))),
            Section("PROJECT", (Row("folder", data["project"]),
                                Row("configuration", ctx.project_path or "none found"))),
            Section("PATHS OF THE PROFILE", tuple(Row(name, folder) for name, folder in data["paths"].items())
                    or ("none: those of the project are used",)),
        )))

    def action_paths(self, chosen=None):
        """Every folder familiar works with and where it is set; Enter changes one (chosen: the one highlighted)."""
        folders = path_rows(actions.act_config.check(self.ctx), self.ctx.profile_data.get("paths", {}), self.ctx.user)

        def answered(index):
            if index is not None:
                self._change_path(folders[index] if index < len(folders) else None)

        self.push_screen(PathsScreen(self.ctx.profile, folders, chosen), answered)

    def _change_path(self, folder, typed=None):
        """Ask for another folder (folder None: for a new one) and use it at once, then the list again; after an error
        the dialog comes back with what was typed."""
        if folder and folder.shared and self.running:  # they work with the folder they started with
            self.notify(f"{self.busy} is running: change the path {folder.name} when it ends", severity="warning")
            self.action_paths(folder.name)
            return

        def answered(found):
            if found is None or (folder and found[1] == tilde(folder.value)):  # Esc, Cancel, or nothing changed
                self.action_paths(folder and folder.name)
                return
            name, path = found
            try:
                if folder and folder.shared:
                    data = actions.act_config.set_path(self.ctx, name, path or None, clear=not path)
                    text = "\n".join(actions.act_config.path_lines(data))
                    if not self._read_again("use the new folder"):
                        return
                else:
                    data = actions.act_profile.set_path(self.ctx, name, path or None, clear=not path)
                    text = f"profile {data['profile']}: " + (f"{name} = {data['path']}" if path else f"no path {name}")
                    self._reload_project()
            except FamiliarError as e:
                self._tell("path", e)
                self._change_path(folder, found)
                return
            self.notify(tilde(text), timeout=10)
            self.action_paths(name)

        self.push_screen(PathScreen(self.ctx.profile, folder, typed), answered)

    def _reload_project(self):
        """The project configuration again, with the [paths] of the profile as they are now (the --config and the
        --path of the start stay)."""
        ctx = self.ctx
        try:
            data = profiles.load(ctx.profile)
            proj = (loading.load(ctx.project_path, data.get("paths"), ctx.flag_paths, ctx.cwd) if ctx.project_path
                    else None)
        except FamiliarError as e:
            self._tell("project reload", e)
            return
        self.ctx = dataclasses.replace(ctx, profile_data=data, project=proj)
        self.refresh_panels()

    def action_switch_profile(self):
        """Another profile for this TUI only (a profile is never switched for other runs): its project, its roles,
        its log. Not while an action runs: it works with the profile it started with."""
        if self.running:
            self.notify(f"{self.busy} is running: switch the profile when it ends", severity="warning")
            return
        names = profiles.names()  # only the names: a damaged file of one profile does not keep from the others
        shown = [f"{name}  (in use)" if name == self.ctx.profile else name for name in names]

        def answered(index):
            if index is not None and names[index] != self.ctx.profile:
                self._switch_to(names[index])

        self.push_screen(ChooseScreen("Switch to the profile:", shown), answered)

    def action_profile_create(self):
        """familiar profile create; then the question whether this TUI switches to the new profile."""
        self._ask_profile()

    def _ask_profile(self, *values):
        def answered(found):
            if found is None:  # Esc, Cancel
                return
            name, folder, file = found
            self.ctx.log.info("tui: profile create")
            try:
                actions.act_profile.create(self.ctx, name, folder or None, file or None)
            except FamiliarError as e:
                self._tell("profile create", e)
                self._ask_profile(found)  # what was typed is there to correct
                return
            if self.running:
                self.notify(f"profile '{name}' created; {self.busy} is running: switch to it when it ends (p)")
                return
            self.notify(f"profile '{name}' created")
            self.push_screen(ConfirmScreen(f"Switch this TUI to profile {name}?"),
                             lambda yes: self._switch_to(name) if yes else None)

        self.push_screen(ProfileScreen(*values), answered)

    def _open(self, options, chosen_by):
        """A new Context, as a run of the command line opens it (every file read again), for this TUI."""
        new = context.open_context(options, cwd=self.ctx.cwd)
        new = dataclasses.replace(new, chosen_by=chosen_by)
        new.ui = TuiUi(self, "familiar")
        return new

    def _use(self, new):
        """The TUI works with the Context new from now on: the panels, the top bar."""
        old = self.ctx
        # the log of the start is closed by the command line; a profile opened again has the same log already
        if old.log is not self.started_log and old.log is not new.log:
            log.close(old.log)
        self.ctx, self.boards_error = new, None
        self.refresh_panels()

    def _read_again(self, what):
        """Every configuration file read again, as a run of the command line reads them (the profile of now, its
        project configuration, the --path of the start), and used by the TUI at once. False when an action runs (it
        works with the configuration it started with) or a file is wrong: the error in a dialog, the TUI goes on
        with what it had."""
        if self.running:
            self.notify(f"{self.busy} is running: {what} when it ends", severity="warning")
            return False
        ctx = self.ctx
        options = context.Options(ctx.profile, str(ctx.project_path) if ctx.project_path else None,
                                  [f"{name}={value}" for name, value in (ctx.flag_paths or {}).items()], ctx.debug)
        try:
            new = self._open(options, ctx.chosen_by)
        except FamiliarError as e:
            self._failed(what, e)
            self.push_screen(InfoScreen(what, (Row("problem", e, kind="problem"), "",
                                               "the TUI goes on with the configuration it had")))
            return False
        self._use(new)
        return True

    def action_config_check(self):
        """familiar config check: the files read again, then what they give."""
        if self._read_again("check the configuration"):
            data = actions.act_config.check(self.ctx)
            files = [Row("profile", data["profile"], f"chosen by {data['chosen_by']}"),
                     Row("profile file", data["profile_file"]),
                     Row("user config", data["user_config"] or "none, defaults used"),
                     Row("mode", data["mode"], "a bare familiar opens it"),
                     Row("project config", data["project_config"] or "none found",
                         None if data["project_config"] else "familiar.toml here or above, or --config FILE")]
            if data["project_config"]:
                trusted = data["project_trusted"]
                files.append(Row("trusted", "yes" if trusted else "no", None if trusted else
                                 "asked before the first run; Settings, Trust the configuration"))
                if data["pipelines_config"]:
                    files.append(Row("pipelines", data["pipelines_config"]))
                    files.append(Row("trusted", "yes" if data["pipelines_trusted"] else "no"))
            folders = list((data["paths"] or {}).items()) + [(f"{name} folder", entry)
                                                             for name, entry in data["user_paths"].items()]
            sections = [Section("Files", files),
                        Section("Paths", tuple(Row(name, entry["path"], f"from {entry['from']}")
                                               for name, entry in folders))]
            self.push_screen(InfoScreen("configuration", sections, end=("configuration OK", "ok"), tabs=True))

    def action_doctor(self):
        """familiar doctor: the files read again, then every check (in the background: it reads the ports)."""
        if self._read_again("run the doctor"):
            def done(found):
                rows = [Row(f.status, f.message, f.hint if f.status != "ok" else None, f.status) for f in found]
                worst = next((s for s in ("problem", "warning") if any(f.status == s for f in found)), "ok")
                self.push_screen(InfoScreen("doctor", rows, end=(actions.act_doctor.summary(found), worst)))

            self.work("doctor", actions.act_doctor.check, done)

    def _switch_to(self, name):
        old = self.ctx
        try:
            new = self._open(context.Options(profile=name, debug=old.debug), "switched in the TUI")
        except FamiliarError as e:
            self._failed("profile switch", e)
            self.notify(f"profile {name}: {e}", severity="error", timeout=10)
            return
        old.log.info("tui: profile switched to %s", name)
        new.log.info("tui: profile switched from %s", old.profile)
        self._use(new)
        self.notify(f"profile {name}" + ("" if new.project_path else ": no project configuration found"))

    # --- the outputs of the commands (what the builds left) ----------------------------------------------------------

    def action_outputs(self):
        """familiar output list and output remove: the outputs that exist, to tick; the core asks before it removes
        them. Not while a command runs (a build may write there now); a monitor does not matter."""
        runs = ", ".join(ui.name for ui in self.running if not ui.yields)
        if runs:
            self.notify(f"{runs} is running: see the outputs when it ends", severity="warning")
            return

        def listed(rows):
            if not rows:
                self.notify("no outputs")
                return
            lines = [actions.act_output.line(self.ctx.project, row) for row in rows]
            self.push_screen(OutputsScreen(lines),
                             lambda chosen: self._remove_outputs([rows[i] for i in chosen or ()]))

        self.work("output list", actions.act_output.list_all, listed)  # in the background: it adds up the sizes

    def _remove_outputs(self, rows):
        if not rows:  # Esc, Close
            return

        def action(ctx):
            try:
                return actions.act_output.remove(ctx, rows)
            finally:
                self.from_thread(self.refresh_panels)  # what is built now, also when only some could be removed

        def done(removed):
            self.notify(f"removed {len(removed)} folder(s), {actions.act_output.mib(sum(r['size'] for r in removed))}")

        self.work("output remove", action, done)
