# SPDX-License-Identifier: Apache-2.0
"""The Ui of the TUI (familiar.common.ui.Ui): the questions of the actions as dialogs, notices as notifications.

Every action runs in its own worker thread with its own TuiUi: its own stop, its own output. A question is moved to
the app thread (call_from_thread) and the worker waits for the answer; questions of several actions wait for each
other (one dialog at a time), and each dialog says which action asks. A dialog has the same meaning as the question
in the terminal: No is the default, Esc is no.
"""

import threading

from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, OptionList, Static

from ..common.errors import UsageError
from ..common.ui import PartUi
from .window import Window

WAIT_S = 0.1  # how often a waiting worker checks that the app is still there


class ConfirmScreen(Window):
    """The details (warnings, what would happen) and a question: dismissed with True (Yes) or False (No, Esc)."""

    BINDINGS = [("escape", "answer(False)", "No"), ("n", "answer(False)", "No"), ("y", "answer(True)", "Yes"),
                ("up", "scroll(-1)", "Up"), ("down", "scroll(1)", "Down"), ("pageup", "scroll(-10)", "Page up"),
                ("pagedown", "scroll(10)", "Page down")]
    DEFAULT_CSS = """
    ConfirmScreen { align: center middle; }
    ConfirmScreen > Vertical { width: 90; max-width: 95%; height: auto; max-height: 90%; border: round $warning;
                               padding: 1 2; background: $surface; }
    ConfirmScreen VerticalScroll { height: auto; }
    ConfirmScreen .question { text-style: bold; margin-top: 1; }
    ConfirmScreen .source, ChooseScreen .source { color: $text-muted; margin-bottom: 1; }
    ConfirmScreen Horizontal { height: auto; margin-top: 1; }
    ConfirmScreen Button { margin-right: 2; }
    """

    FRAME = 12  # lines of the window that are not the details: the border, who asks, the question, the buttons

    def __init__(self, question, details=(), source=None):
        super().__init__()
        self.question, self.details, self.source = question, list(details), source

    def compose(self):
        with Vertical():
            if self.source:
                yield Static(f"asked by: {self.source}", classes="source", markup=False)
            if self.details:
                with VerticalScroll(can_focus=False):  # the arrows scroll it from the buttons
                    yield Static("\n".join(self.details), markup=False)
            yield Static(self.question, classes="question", markup=False)
            with Horizontal():
                yield from self.buttons()

    def buttons(self):
        """The buttons of the answers; the one of no (#no) has the focus."""
        return [Button("No", id="no"), Button("Yes", id="yes", variant="warning")]

    def on_mount(self):
        self.query_one("#no").focus()

    def on_resize(self, event):
        """The question and the buttons are always in sight; details that do not fit scroll."""
        wraps = len(self.question) // max(1, min(84, event.size.width * 95 // 100 - 6))
        for text in self.query(VerticalScroll):
            text.styles.max_height = max(3, event.size.height * 9 // 10 - self.FRAME - wraps)

    def action_scroll(self, lines):
        for text in self.query(VerticalScroll):
            text.scroll_relative(y=lines, animate=False)

    def on_button_pressed(self, event):
        self.dismiss(event.button.id == "yes")

    def action_answer(self, answer):
        self.dismiss(answer)


class ChooseScreen(Window):
    """A question and its options: dismissed with the index of the chosen one, or None (Esc)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    ChooseScreen { align: center middle; }
    ChooseScreen > Vertical { width: 90; max-width: 95%; height: auto; max-height: 90%; border: round $accent;
                              padding: 1 2; background: $surface; }
    ChooseScreen .question { text-style: bold; margin-bottom: 1; }
    ChooseScreen OptionList { height: auto; max-height: 15; }
    """

    def __init__(self, question, options, source=None):
        super().__init__()
        self.question, self.options, self.source = question, [str(o) for o in options], source

    def compose(self):
        with Vertical():
            if self.source:
                yield Static(f"asked by: {self.source}", classes="source", markup=False)
            yield Static(self.question, classes="question", markup=False)
            yield OptionList(*self.options, markup=False)  # a text may hold [ ]

    def on_mount(self):
        options = self.query_one(OptionList)
        options.highlighted = 0
        options.focus()

    def on_option_list_option_selected(self, event):
        self.dismiss(event.option_index)


class TuiUi:
    """The view of the TUI for one action: name (e.g. "run flash small"), here: what the Boards panel says of a port
    it uses ("monitor", "flash"), yields: it gives its port to another action that needs it (a monitor, after a yes)
    and goes on when that ends.
    Asked from the worker thread of the action, never from the app thread."""

    def __init__(self, app, name, here=None, yields=False):
        self.app, self.name, self.here, self.yields = app, name, here or name, yields
        self.stop, self.pause = threading.Event(), threading.Event()
        self.ended = threading.Event()  # set by the app when the action has ended
        self.other = None  # the TuiUi of the action it gave its port to
        self.direct = False  # no terminal for the programs: their output always comes to output
        self.stop_key = "s"
        self.output = None  # the TabOutput of the action, once it has one
        self.parts = {}  # name -> the Output of each of its parts: one tile for all the steps of a board

    def _ask(self, screen):
        """Show screen on the app thread and wait for its result, after the dialogs of other actions; None if the
        app closes meanwhile."""
        done, result = threading.Event(), []

        def answered(value):
            result.append(value)
            done.set()

        while not self.app.dialog_lock.acquire(timeout=WAIT_S):
            if not self.app.is_running:
                return None
        try:
            self.app.from_thread(self.app.push_screen, screen, answered)
            while not done.wait(WAIT_S):
                if not self.app.is_running:
                    return None
            return result[0]
        finally:
            self.app.dialog_lock.release()

    def confirm(self, question, details=(), yes=False):
        if yes:
            return True
        return bool(self._ask(ConfirmScreen(question, details, self.name)))

    def choose(self, question, options, hint):
        index = self._ask(ChooseScreen(question, options, self.name))
        if index is None:
            raise UsageError(f"{question}: no answer")
        return index

    def notice(self, text):
        """A notification, and a line in the tile of the action, when it has one already."""
        if self.output is not None:
            self.output.note(f"familiar: {text}")
        self.app.from_thread(self.app.notify, text)

    def waiting(self, on, text):
        """A line in the tile and its mark, without a notification: a board that restarts in a loop would fill the
        screen with them."""
        self.output.note(f"familiar: {text}")
        self.app.from_thread(self.app.mark_output, self.output.output, "waiting" if on else "running")

    def port_users(self, device):
        return self.app.port_users(device, self)

    def take_port(self, device, yielding):
        return self.app.take_port(device, self, yielding)

    def release_port(self, device):
        self.other = self.app.release_port(device, self) or self.other

    def yielded_to(self):
        return None if self.other is None or self.other.ended.is_set() else self.other.name

    def part(self, name, lock, width=0):
        """The view of one of the things that work at once in this action, with a tile of its own (TuiPart)."""
        part = TuiPart(self, name, lock)
        return part if part.output is not None else PartUi(self, name, lock, width)  # None: the app closes


class TuiPart(TuiUi):
    """The view of one of several things that work at once in the action of parent (familiar.common.ui.PartUi: the
    same in a terminal). Its output is in its own tile, next to that of the action, which tells the course of them all.
    Its parts have no tiles: their lines come to this one, with their names. The ports are of the action, until its
    end."""

    def __init__(self, parent, name, lock):
        super().__init__(parent.app, f"{parent.name}, {name}", parent.here)
        self.parent, self.part_name, self.lock, self.stop = parent, name, lock, parent.stop
        self.output = self.app.from_thread(self.app.part_output, self)

    def _tell(self, text):
        with self.lock:
            self.parent.output.note(f"familiar: {self.part_name} | {text}")

    def notice(self, text):
        """In both tiles; without a notification: several boards at once would fill the screen with them."""
        self.output.note(f"familiar: {text}")
        self._tell(text)

    def end(self, status):
        self.output.close()
        self._tell(status)
        self.app.from_thread(self.app.mark_output, self.output.output, status)

    def port_users(self, device):
        return self.parent.port_users(device)

    def take_port(self, device, yielding):
        return self.parent.take_port(device, yielding)

    def release_port(self, device):
        self.parent.release_port(device)

    def yielded_to(self):
        return self.parent.yielded_to()

    def part(self, name, lock, width=0):
        return PartUi(self, name, lock, width)
