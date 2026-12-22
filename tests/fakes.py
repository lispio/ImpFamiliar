# SPDX-License-Identifier: Apache-2.0
"""What several test files put in place of the real thing: a view (FakeUi) and a serial port (FakeSerial)."""

import io
import threading
import time

from familiar.common.ui import PartUi


class FakeUi:
    """A view for the tests of the actions: the answers are given in advance, what was asked and told is kept."""

    def __init__(self, answers=()):
        self.answers = list(answers)  # confirm: True or False; choose: an index; in the order they are asked
        self.asked = []  # (question, details or options)
        self.notices = []
        self.stop, self.pause = threading.Event(), threading.Event()
        self.others = []  # what yielded_to says, one after another: the action that has the port; then None
        self.direct = False  # as in the TUI: the output of programs comes to output, through the pipe
        self.stop_key = "Ctrl+C"
        self.output = io.BytesIO()

    def confirm(self, question, details=(), yes=False):
        self.asked.append((question, list(details)))
        return True if yes else self.answers.pop(0)

    def choose(self, question, options, hint):
        self.asked.append((question, list(options)))
        return self.answers.pop(0)

    def notice(self, text):
        self.notices.append(text)

    def waiting(self, on, text):
        self.notices.append(text)

    here = ()  # the other actions of the view on a port, as port_users gives them: [(name, yields)]

    def port_users(self, device):
        return list(self.here)

    def take_port(self, device, yielding):
        self.taken = (device, list(yielding))
        return list(yielding)

    def release_port(self, device):
        self.taken = None

    def yielded_to(self):
        return self.others.pop(0) if self.others else None

    def part(self, name, lock, width=0):
        return PartUi(self, name, lock, width)


class FakeSerial:
    """A port in place of a real one: read gives the pieces, then nothing."""

    def __init__(self, pieces):
        self.pieces, self.closed = list(pieces), False

    def read(self, size):
        if self.pieces:
            return self.pieces.pop(0)
        time.sleep(0.02)
        return b""

    def close(self):
        self.closed = True
