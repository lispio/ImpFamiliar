# SPDX-License-Identifier: Apache-2.0
"""The boards, for FamiliarApp: add, remove, rename, their roles, their linked devices and their ports, their note;
the roles of the profile."""

from ... import actions
from ...boards import catalog, inventory
from ...config import profiles
from ...common.errors import FamiliarError
from ..dialogs.board import NEW_ROLE, AddBoardScreen, LinkScreen, PortScreen, RoleDefScreen, part_options, tool_list
from ..info import InfoScreen, Row, tilde
from ..panels import BoardsPanel, is_port
from ..ui import ChooseScreen


class Boards:
    """A part of FamiliarApp: self is the app."""

    # --- the boards: add, remove, rename, their roles ----------------------------------------------------------------

    def action_add_board(self):
        key = self.query_one(BoardsPanel).board()
        if key is None:
            self.notify("no board to add", severity="warning")
            return
        if not is_port(key):
            self.notify(f"board '{key}' is in your collection already", severity="warning")
            return
        self._add_board(key)

    def _add_board(self, port, values=None, said=()):
        """The dialog that adds the unknown board on port; values, said: after Read id (AddBoardScreen)."""
        try:
            data = actions.act_board.details(self.ctx, port)
            types = [t for t in actions.act_board.type_rows(self.ctx) if t["name"] in data["types"]]
        except FamiliarError as e:
            self._tell("board details", e)
            return
        if not types:
            self.notify(f"no board type for USB {data['usb']} ({port}): write one in {tilde(catalog.types_path())}, or "
                        "in [[types]] of the project", severity="warning", timeout=10)
            return

        def answered(found):
            if found is None:  # Esc, Cancel
                return
            what, fields = found
            if what == "read":
                self._read_id(port, fields)
            elif fields["role"] == NEW_ROLE:
                self._new_role(lambda new, meaning: add(fields, new, meaning))
            else:
                add(fields, fields["role"])

        def add(fields, role, meaning=None):
            def action(ctx):
                if role:
                    inventory.check_name(role, "role")  # before it is added: a wrong role adds nothing
                for tool in fields["tools"]:
                    inventory.check_name(tool, "tool")  # as the role: before a new role is defined
                if meaning is not None:  # a new role: defined first, so a wrong one adds nothing
                    actions.act_role.add_role(ctx, role, meaning)
                data = actions.act_board.add(ctx, fields["name"], port, fields["type"], fields["id"] or None,
                                             fields["tools"])
                if role:
                    actions.act_board.set_role(ctx, fields["name"], role)
                return data

            def done(data):
                self.notify(f"board '{data['name']}' added ({data['type']})" + (f", role {role}" if role else "")
                            + (f", tools {', '.join(data['tools'])}" if data["tools"] else ""))
                self.refresh_boards()

            self.work("board add", action, done)

        self.push_screen(AddBoardScreen(port, self._roles(), types, data["has_id"], values, said), answered)

    def _read_id(self, port, fields):
        """familiar board identify: the core asks first; its output in a tile, then in the dialog again, with fields."""
        with self.port_lock:
            user = self.taken.get(port)
        if user is not None:
            self.notify(f"port {port} is in use here by {user.name}: stop it first", severity="warning")
            return

        def done(result):
            out, state = result
            self.mark_output(out.output, state)
            if state == "ok":
                said = [line for line in out.output.lines() if line.strip() and not line.startswith("familiar:")]
                self._add_board(port, fields, said)

        self.work(f"identify {port}", lambda ctx: self._run_output(
            ctx, f"identify {port}", f"identify {port}",
            lambda: actions.act_board.identify(ctx, port, fields["type"])[0]), done, here="identify")

    # --- the boards: their linked devices and their ports -------------------------------------------------------------

    def _link_device(self, port):
        names = list(inventory.load())
        if not names:
            self.notify("no board in your collection to link it with: add one first (a)", severity="warning")
            return

        def done(data):
            monitor = ("" if data["monitor"] else "; choose the port for its monitor: Ports")
            self.notify(f"'{data['link']}' is linked with board '{data['name']}' (port {', '.join(data['ports'])})"
                        f"{monitor}", timeout=10)
            self.refresh_boards()
            self.query_one(BoardsPanel).choose(data["name"])
            self.show_board(data["name"])

        def answered(found):
            if found is not None:
                self.work("board link", lambda ctx: actions.act_board.link(ctx, found[0], port, found[1]), done)

        self.push_screen(LinkScreen(port, names), answered)

    def _board_ports(self, data):
        """Ports in the details of a board: its ports and its linked devices; one of them is changed."""
        name, parts = data["board"], part_options(data)

        def chosen(index):
            if index is None:
                return
            _, port, link = parts[index]
            if port is None:
                self._unlink_device(name, link)
            else:
                self.push_screen(PortScreen(name, port), lambda answer: self._set_port(name, port["interface"], answer))

        self.push_screen(ChooseScreen(f"ports of board {name}: choose one to change it", [text for text, *_ in parts]),
                         chosen)

    def _set_port(self, name, number, answer):
        if answer is None:
            return
        what, text = answer

        def done(data):
            about = [f"called {data['port_name']}" if data["port_name"] else "without a name"]
            about += ["the monitor opens it"] if data["monitor"] else []
            self.notify(f"port {data['port']} of board '{name}': {', '.join(about)}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board port", lambda ctx: actions.act_board.set_port(
            ctx, name, number, what == "monitor", text if what == "name" else None, what == "clear"), done)

    def _unlink_device(self, name, link):
        def action(ctx):
            if not ctx.ui.confirm(f"Unlink '{link}' from board '{name}'?",
                                  ["What you have set for its ports (names, the monitor) goes too."]):
                raise FamiliarError("nothing was done")
            return actions.act_board.unlink(ctx, name, link)

        def done(data):
            self.notify(f"'{link}' is no longer linked with board '{name}'")
            self.refresh_boards()
            self.show_board(name)

        self.work("board unlink", action, done)

    def _new_role(self, then):
        """The dialog of a new role; then(name, what it means) after Save (the caller defines it, in its worker)."""
        def answered(found):
            if found is not None:  # Esc, Cancel: nothing
                then(*found)

        self.push_screen(RoleDefScreen(f"a new role in profile {self.ctx.profile}"), answered)

    def action_remove_board(self):
        key = self.query_one(BoardsPanel).board()
        if key is None or is_port(key):
            self.notify("no board of your collection is highlighted", severity="warning")
            return
        self._remove_board(key)

    def _rename_board(self, old, new):
        """The new name from the dialog; the board stays highlighted under it, so the next action is on it too."""
        new = (new or old).strip()  # Esc, Cancel or an empty field: the name stays as it was
        if not new or new == old:
            return

        def done(data):
            options = self.last_options.pop(("monitor", old), None)
            if options is not None:
                self.last_options["monitor", new] = options
            self.notify(f"board '{data['old']}' is now '{data['new']}' (its roles in every profile too)")
            panel = self.query_one(BoardsPanel)
            panel.renamed(old, new)
            self.refresh_boards()
            panel.choose(new)
            self.show_board(new)

        self.work("board rename", lambda ctx: actions.act_board.rename(ctx, old, new), done)

    def _remove_board(self, name):
        """Remove a board from the collection: the core asks first (No has the focus)."""
        def done(data):
            self.notify(f"board '{data['name']}' removed")
            self.refresh_boards()

        self.work("board remove", lambda ctx: actions.act_board.remove(ctx, name), done)

    def _set_role(self, name, role, meaning=None):
        """The role chosen for a board; NEW_ROLE: the dialog of a new role first, then it is defined and given."""
        if role is None:  # Esc: the role stays as it was
            return
        if role == NEW_ROLE:
            self._new_role(lambda new, what: self._set_role(name, new, what))
            return

        def action(ctx):
            if meaning is not None:
                actions.act_role.add_role(ctx, role, meaning)
            return actions.act_board.set_role(ctx, name, role or None, clear=not role)

        def done(data):
            self.notify(f"board '{name}' " + (f"is {data['role']}" if data["role"] else "has no role") +
                        f" in profile {self.ctx.profile}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board role", action, done)

    def _set_extra_roles(self, name, current, chosen):
        """The extra roles chosen in the dialog: the ones taken away go first, then the new ones, by the core."""
        if chosen is None:  # Esc, Cancel: they stay as they were
            return

        def action(ctx):
            data = None
            for role in [r for r in current if r not in chosen]:
                data = actions.act_board.remove_extra(ctx, name, role)
            for role in [r for r in chosen if r not in current]:
                data = actions.act_board.add_extra(ctx, name, role)
            return data or {"name": name, "role": actions.act_board.role_of(ctx, name),
                            "extra_roles": actions.act_board.extra_roles_of(ctx, name)}

        def done(data):
            extra = ", ".join(data["extra_roles"]) or "none"
            self.notify(f"board '{name}' is {data['role']} in profile {self.ctx.profile}, extra roles: {extra}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board extra roles", action, done)

    def action_roles(self):
        """The roles and the boards with each, in this profile (familiar role list)."""
        try:
            rows = actions.act_role.roles(self.ctx)
        except FamiliarError as e:
            self._tell("role list", e)
            return
        self.push_screen(InfoScreen(f"roles of the boards in profile {self.ctx.profile}",
                                    self._role_rows(rows) or [actions.act_role.no_roles(self.ctx.profile)]))

    def _role_rows(self, roles):
        file = self.ctx.project.path.name if self.ctx.project else None
        shown = []
        for row in roles:
            meaning, parts = actions.act_role.role_about(row, file, self.ctx.profile)
            shown.append(Row(row["name"], meaning or None, "\n".join(parts), "name" if row["allowed"] else "warning"))
        return shown

    # --- the roles of the profile, the note of a board ---------------------------------------------------------------

    def action_role_add(self):
        def add(name, meaning):
            self.work("role add", lambda ctx: actions.act_role.add_role(ctx, name, meaning),
                      lambda data: self.notify(f"role '{data['name']}' added in profile {self.ctx.profile}"))

        self._new_role(add)

    def _own_role(self, question, then):
        """Choose a role defined in this profile (those of the project change in its file), then then(name)."""
        try:
            own = list(profiles.defined_roles(self.ctx.profile))
        except FamiliarError as e:
            self._tell("roles of the profile", e)
            return
        if not own:
            self.notify(f"no roles of your own in profile {self.ctx.profile}: add one (Roles, Add a role); the roles "
                        "of the project change in its file", severity="warning", timeout=10)
            return
        self.push_screen(ChooseScreen(question, own), lambda index: index is not None and then(own[index]))

    def action_role_help(self):
        def chosen(name):
            def answered(found):
                if found is None:
                    return
                def done(data):
                    self.notify(f"role '{name}': " + (data["help"] or "(what it means is not said)"))

                self.work("role help", lambda ctx: actions.act_role.set_role_help(ctx, name, found[1]), done)

            meaning = profiles.defined_roles(self.ctx.profile).get(name, "")
            self.push_screen(RoleDefScreen(f"what role {name} means", name, meaning), answered)

        self._own_role("Which role?", chosen)

    def action_role_remove(self):
        def chosen(name):
            self.work("role remove", lambda ctx: actions.act_role.remove_role(ctx, name),
                      lambda data: self.notify(f"role '{name}' removed from profile {self.ctx.profile}"))

        self._own_role("Remove which role?", chosen)

    def _save_note(self, name, text):
        if text is None:  # Esc, Cancel: the note stays as it was
            return
        text = text.strip()

        def done(data):
            self.notify(f"board '{name}' {'has a new note' if data['note'] else 'has no note'}")
            self.refresh_boards()
            self.show_board(name)

        self.work("board note", lambda ctx: actions.act_board.set_note(ctx, name, text or None, clear=not text), done)

    def _save_tools(self, name, text):
        """The tools of the window Tools (ToolsScreen): written; empty takes them away; None (Esc) changes nothing."""
        if text is None:
            return
        tools = tool_list(text)

        def done(data):
            self.notify(f"board '{name}': " + (f"tools {', '.join(data['tools'])}" if data["tools"]
                                               else "no tools: any command fits it"))
            self.refresh_boards()
            self.show_board(name)

        self.work("board tools", lambda ctx: actions.act_board.set_tools(ctx, name, tools, clear=not tools), done)
