# SPDX-License-Identifier: Apache-2.0
"""A new pipeline (familiar pipeline create): the window with its name and steps, the list of what a step may do, and
the form of one step, with only the fields that step has.

A step is kept as its entry, as in the file of the pipelines ({"run": "build", "variant": "small"}), and whether it
starts together with the one before it. What the steps say is checked by the core, when the pipeline is saved."""

import shlex
from typing import NamedTuple

from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import (Button, Checkbox, Input, OptionList, Select, Static, TabbedContent, TabPane,
                             Tabs)
from textual.widgets.option_list import Option

from ...common import runner
from ...common.errors import FamiliarError
from ...project.pipeline import label
from ..info import tilde
from ..ui import ConfirmScreen
from .common import Dialog

OF_VARIANT = ("", "", False)  # in the place of a board: no role in the step, the one of its variant is used


class Item(NamedTuple):
    """A step of the window: its entry, and whether it starts together with the one before it."""

    entry: dict
    together: bool = False


def kind_of(entry):
    """("run", "build") of an entry: what it does, and its name (None: the monitor)."""
    kind = next(k for k in ("run", "script", "monitor", "pipeline") if k in entry)
    return kind, None if kind == "monitor" else entry[kind]


def grouped(items):
    """The Items with those that start together in one list: [[item, ...], ...]."""
    groups = []
    for item in items:
        if item.together and groups:
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def items_of(steps):
    """The Items of the steps as in the file: those of a group (parallel = [...]) start together."""
    items = []
    for step in steps:
        group = step.get("parallel")
        if isinstance(group, list):
            items += [Item(dict(entry), together=number > 0) for number, entry in enumerate(group)]
        else:
            items.append(Item(dict(step)))
    return items


def steps_of(items):
    """The steps as in the file. In a group parallel = true is left out: there every step works on all its boards at
    once already."""
    return [group[0].entry if len(group) == 1 else
            {"parallel": [{k: v for k, v in item.entry.items() if k != "parallel"} for item in group]}
            for group in grouped(items)]


def lines_of(items):
    """A line for each Item: its number (+ for one that starts together with the one before), what it does and how."""
    lines = []
    for number, group in enumerate(grouped(items), 1):
        for i, (entry, _) in enumerate(group):
            how = [f"role {entry['role']}" + (" (also as an extra one)" if entry.get("extra") else "")
                   ] if "role" in entry else []
            how += [text for key, text in (("reset", "restart first"), ("parallel", "all its boards at once"),
                                           ("save", "save the output")) if entry.get(key)]
            how += [f"-- {shlex.join(entry['args'])}"] if "args" in entry else []
            how += [text.format(entry[key]) for key, text in (("delay", "wait {} before"), ("duration", "for {}"))
                    if key in entry]
            lines.append(f"{'  +' if i else f'{number:>2}.'} {label(*kind_of(entry), entry.get('variant'))}"
                         + (f"  ({', '.join(how)})" if how else ""))
    return lines


class WhatScreen(Dialog):
    """What a step does, a tab for each kind: a command, the monitor, a script or another pipeline. Left and Right
    change the tab, Up and Down the row; dismissed with (kind, name) (Enter, a click), or None (Esc). choices: from
    actions.act_pipeline.listing.choices."""

    BINDINGS = [Binding("left", "tab(-1)", "Tab before", show=False),
                Binding("right", "tab(1)", "Next tab", show=False)]
    DEFAULT_CSS = """
    WhatScreen TabbedContent, WhatScreen ContentSwitcher { height: auto; }
    WhatScreen TabPane { height: auto; padding: 1 0 0 0; }
    WhatScreen OptionList { border: none; padding: 0; background: $surface; }
    WhatScreen OptionList:focus { border: none; }
    """
    FRAME = 9  # lines of the window that are not the rows: the border, the title, the tabs

    def __init__(self, choices):
        super().__init__()
        self.kinds = {  # the kind: the title of its tab, its rows (name, help), what to say without them
            "run": ("Commands", choices["commands"], "no commands in the configuration of the project"),
            "monitor": ("Monitor", [{"name": "monitor", "help": "what a board writes; its options come next"}], ""),
            "script": ("Scripts", choices["scripts"], "no scripts: the folder scripts in [paths]"),
            "pipeline": ("Pipelines", choices["pipelines"], "no pipeline another one can run"),
        }

    def compose(self):
        with Vertical():
            yield Static("what does the step do?", classes="title", markup=False)
            with TabbedContent():
                for kind, (title, rows, none) in self.kinds.items():
                    width = max((len(row["name"]) for row in rows), default=0)
                    with TabPane(title, id=kind):
                        yield OptionList(*[Option(Content(f"{row['name']:<{width}}  {row['help'] or ''}".rstrip()))
                                           for row in rows] or [Option(Content(none), disabled=True)])

    def on_mount(self):
        self.query_one(Tabs).can_focus = False  # the rows have the focus, always
        for kind, (_, rows, _) in self.kinds.items():
            self.query_one(f"#{kind} OptionList", OptionList).highlighted = 0 if rows else None

    def on_resize(self, event):
        most = max(len(rows) for _, rows, _ in self.kinds.values())
        for shown in self.query(OptionList):  # the same height in every tab
            shown.styles.max_height = shown.styles.height = max(3, min(most, event.size.height - self.FRAME))

    def action_tab(self, step):
        tabs = self.query_one(Tabs)
        tabs.action_next_tab() if step > 0 else tabs.action_previous_tab()

    def on_tabbed_content_tab_activated(self, event):
        event.pane.query_one(OptionList).focus()

    def on_option_list_option_selected(self, event):
        kind = self.query_one(TabbedContent).active
        self.dismiss((kind, None if kind == "monitor" else self.kinds[kind][1][event.option_index]["name"]))


class StepScreen(Dialog):
    """One step, with the fields of its kind. Dismissed with its Item (Enter in a field, OK), or None (Esc, Cancel).
    A wrong value is told here and the dialog stays. what: (kind, name); first: there is no step before it; item: what
    the fields hold, of a step that changes."""

    DEFAULT_CSS = """
    StepScreen VerticalScroll { height: auto; }
    StepScreen #error { color: $error; height: auto; }
    StepScreen .times, StepScreen SelectCurrent { margin-top: 0; }
    StepScreen .times Input { width: 1fr; }
    StepScreen Checkbox { border: none; padding: 0; }
    StepScreen Checkbox:focus { border: none; }
    StepScreen .checks { height: auto; margin-top: 1; }
    """
    FRAME = 12  # lines of the window that are not the fields: the border, the title, an error, the buttons

    def __init__(self, what, choices, first, item=None):
        super().__init__()
        self.kind, self.name_of = what
        self.first, self.item = first, item or Item({})
        command = next((c for c in choices["commands"] if c["name"] == self.name_of), None
                       ) if self.kind == "run" else None
        self.variants = {v["name"]: v["role"] for v in command["variants"]} if command else {}
        self.on_board = command["board"] if command else self.kind == "monitor"
        self.takes_args = command["args"] if command else self.kind == "script"
        self.boards = choices["boards"]

    # --- the boards ----------------------------------------------------------------------------------------------

    def _board_options(self):
        """[(text, (board, role, whether it is an extra one))]: the boards with a role. The file gets the role."""
        found = [("the board of the variant (its role)", OF_VARIANT)] if any(self.variants.values()) else []
        width = max((len(b["name"]) for b in self.boards), default=0)
        for b in self.boards:
            about = f"{b['name']:<{width}}  {b['type']}  "
            if b["role"]:
                found.append((f"{about}role {b['role']}", (b["name"], b["role"], False)))
                found += [(f"{about}extra role {role}", (b["name"], role, True)) for role in b["extra_roles"]]
        return found

    def _board_now(self, options):
        """The option of the step as it is: a board with its role; else the first one."""
        entry, values = self.item.entry, [value for _, value in options]
        wanted = (entry.get("role"), entry.get("extra", False))
        if entry and wanted[0] is None:
            return OF_VARIANT if OF_VARIANT in values else values[0]
        return next((v for v in values if v[1:] == wanted), values[0])

    def _role(self):
        """(the role the step works with, or None; whether boards with it as an extra one count)."""
        found = self.query_one("#board", Select).value
        if found is Select.NULL:
            return None, False
        return (self.variants.get(self._variant()), False) if found == OF_VARIANT else found[1:]

    def _tell_role(self):
        """Under the boards: what the choice means, as the file gets a role, not a board."""
        if not self.on_board:
            return
        role, extra = self._role()
        if role is None:
            text = ("the variant has no role: choose a board" if self.variants else "choose a board") \
                if self.query_one("#board", Select).value is not Select.NULL else "no board has a role in this profile"
        else:
            fits = [b for b in self.boards if b["role"] == role or (extra and role in b["extra_roles"])]
            now = ", ".join(b["name"] for b in fits if b["connected"]) or "none"
            text = f"role {role}: every connected board with it{', also as an extra role' if extra else ''}; now: {now}"
        without = [b["name"] for b in self.boards if not b["role"]]
        if without:
            text += f"\nno role yet, so not here: {', '.join(without)} (the panel Boards, Enter, Set role)"
        self.query_one("#role", Static).update(text)

    # --- the form ------------------------------------------------------------------------------------------------

    def compose(self):
        entry = self.item.entry
        with Vertical():
            yield Static(f"step: {label(self.kind, self.name_of, None)}", classes="title", markup=False)
            with VerticalScroll(can_focus=False):
                if self.variants:
                    yield Static("variant", markup=False)
                    yield Select([(Content(name), name) for name in self.variants], allow_blank=False, id="variant",
                                 value=entry.get("variant", next(iter(self.variants))))
                if self.on_board:
                    yield Static("board", markup=False)
                    options = self._board_options()
                    yield Select([(Content(text), value) for text, value in options], allow_blank=not options,
                                 id="board", prompt="none", disabled=not options,
                                 value=self._board_now(options) if options else Select.NULL)
                    yield Static(id="role", classes="hint", markup=False)
                if self.takes_args:
                    yield Static("arguments ({saved}: the file saved by the step before)", markup=False)
                    yield Input(shlex.join(entry.get("args", ())), id="args",
                                placeholder="empty: none" if self.kind == "script" else "empty: its default ones")
                times = [("delay", "wait before it, e.g. 10s")]
                if self.kind != "pipeline":
                    times.append(("duration", "stop after, e.g. 30s"))
                with Horizontal(classes="times"):
                    for key, hint in times:
                        yield Input(entry.get(key, ""), placeholder=hint, id=key)
                with Vertical(classes="checks"):
                    for key, text in self._checks():
                        yield Checkbox(text, self.item.together if key == "together" else entry.get(key, False), id=key)
            yield Static(id="error", markup=False)
            with Horizontal():
                yield Button("OK", id="ok")
                yield Button("Cancel", id="cancel")

    def _checks(self):
        if self.kind == "monitor":
            yield "reset", "restart the board first"
        if self.kind != "pipeline":
            yield "save", "save the output to a file"
        if self.on_board:
            yield "parallel", "on all its boards at once (else one after another)"
        if not self.first:
            yield "together", "start together with the step before"

    def on_mount(self):
        self.query("Select:enabled, Input, Checkbox").first().focus()
        self._tell_role()

    def on_resize(self, event):
        self.query_one(VerticalScroll).styles.max_height = max(3, event.size.height - self.FRAME)

    def on_select_changed(self, event):
        self._tell_role()

    def on_input_submitted(self, event):
        self._done()

    def on_button_pressed(self, event):
        if event.button.id == "ok":
            self._done()
        else:
            self.dismiss(None)

    def _variant(self):
        return self.query_one("#variant", Select).value if self.variants else None

    def _done(self):
        try:
            entry = self._entry()
        except (FamiliarError, ValueError) as e:  # a time, a quote that is not closed
            self.query_one("#error", Static).update(str(e))
            return
        self.dismiss(Item(entry, not self.first and self.query_one("#together", Checkbox).value))

    def _entry(self):
        entry = {self.kind: self.name_of or True}
        if self.variants:
            entry["variant"] = self._variant()
        if self.on_board:
            role, extra = self._role()
            if role is None:
                raise ValueError("choose a board: the step works on the boards with its role")
            if self.query_one("#board", Select).value != OF_VARIANT:
                entry |= {"role": role} | ({"extra": True} if extra else {})
        if self.takes_args:
            args = shlex.split(self.query_one("#args", Input).value)
            entry |= {"args": args} if args else {}
        for field in self.query(".times Input"):
            text = field.value.strip()
            if text:
                runner.parse_duration(text)
                entry[field.id] = text
        return entry | {key: True for key, _ in self._checks()
                        if key != "together" and self.query_one(f"#{key}", Checkbox).value}


class PipelineScreen(Dialog):
    """A new pipeline: its name, what it does, its steps. Enter on a step changes it. save(name, about, steps,
    written): the app checks it and shows what would be written; it calls written() when it is, and the window closes.
    An error is told here (error): nothing typed is lost. entry: a pipeline that is there, to change ({"name",
    "help", "steps"} as in the file); its name stays."""

    BINDINGS = [("escape", "leave", "Cancel"), ("delete", "remove", "Remove the step")]
    DEFAULT_CSS = """
    PipelineScreen > Vertical { width: 110; }
    PipelineScreen .names { margin-top: 0; }
    PipelineScreen #name { width: 1fr; }
    PipelineScreen #does { width: 2fr; }
    PipelineScreen #error { color: $error; height: auto; }
    PipelineScreen Button { min-width: 0; margin-right: 1; }
    """
    FRAME = 18  # lines of the window that are not the steps: the border, the title, the fields, an error, the buttons

    def __init__(self, choices, save, entry=None):
        super().__init__()
        self.choices, self.save, self.entry = choices, save, entry
        self.items = items_of(entry["steps"]) if entry else []
        self.first_state = (entry.get("help", ""), steps_of(self.items)) if entry else None

    def compose(self):
        with Vertical():
            entry = self.entry or {}
            yield Static(f"pipeline {entry['name']}" if entry else "a new pipeline", classes="title", markup=False)
            with Horizontal(classes="names"):
                yield Input(entry.get("name", ""), placeholder="its name, e.g. check", id="name", disabled=bool(entry))
                yield Input(entry.get("help", ""), placeholder="what it does (may be empty)", id="does")
            yield OptionList()
            yield Static(id="error", markup=False)
            with Horizontal():
                for key, text in (("add", "Add step"), ("remove", "Remove"), ("up", "Up"), ("down", "Down"),
                                  ("save", "Save"), ("cancel", "Cancel")):
                    yield Button(text, id=key)

    def on_mount(self):
        self._show(0 if self.items else None)
        self.query_one("#does" if self.entry else "#name").focus()

    def on_resize(self, event):
        for steps in self.query(OptionList):  # none when it comes after the window has closed (Esc at once)
            steps.styles.max_height = max(3, event.size.height - self.FRAME)

    def error(self, text):
        self.query_one("#error", Static).update(tilde(text))

    def _show(self, number=None):
        """The steps, with the one of the index number highlighted."""
        shown = self.query_one(OptionList)
        shown.clear_options()
        shown.add_options([Content(line) for line in lines_of(self.items)]
                          or [Option("no steps yet: Add step", disabled=True)])
        shown.highlighted = number if self.items else None
        for key in ("remove", "up", "down", "save"):
            self.query_one(f"#{key}", Button).disabled = not self.items
        self.error("")

    @property
    def _number(self):
        return self.query_one(OptionList).highlighted if self.items else None

    def _add(self):
        def described(item):
            if item is not None:
                self.items.append(item)
                self._show(len(self.items) - 1)

        def chosen(what):
            if what is not None:
                self.app.push_screen(StepScreen(what, self.choices, not self.items), described)

        self.app.push_screen(WhatScreen(self.choices), chosen)

    def on_option_list_option_selected(self, event):
        if not self.is_active:  # a double click comes twice: one window
            return
        number = event.option_index

        def changed(item):
            if item is not None:
                self.items[number] = item
                self._show(number)

        item = self.items[number]
        self.app.push_screen(StepScreen(kind_of(item.entry), self.choices, number == 0, item), changed)

    def action_remove(self):
        number = self._number
        if number is not None:
            del self.items[number]
            self._settle(min(number, len(self.items) - 1))

    def _move(self, by):
        number = self._number
        if number is not None and 0 <= number + by < len(self.items):
            self.items[number], self.items[number + by] = self.items[number + by], self.items[number]
            self._settle(number + by)

    def _settle(self, number):
        """After a change of the order: the first step has none before it to start together with."""
        if self.items:
            self.items[0] = self.items[0]._replace(together=False)
        self._show(number)

    def action_leave(self):
        now = (self.query_one("#does", Input).value.strip(), steps_of(self.items))
        if (now == self.first_state) if self.entry else not self.items:
            self.dismiss(None)
            return
        lost = "The changes are lost." if self.entry else "The steps of the new pipeline are lost."
        self.app.push_screen(ConfirmScreen(f"Leave without saving? {lost}"),
                             lambda yes: self.dismiss(None) if yes else None)

    def on_input_submitted(self, event):
        self.focus_next()

    def on_button_pressed(self, event):
        key = event.button.id
        if key == "add":
            self._add()
        elif key == "remove":
            self.action_remove()
        elif key in ("up", "down"):
            self._move(-1 if key == "up" else 1)
        elif key == "save":
            self.error("")
            self.save(self.query_one("#name", Input).value.strip(), self.query_one("#does", Input).value.strip(),
                      steps_of(self.items), lambda: self.dismiss(None))
        else:
            self.action_leave()
