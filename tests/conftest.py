# SPDX-License-Identifier: Apache-2.0
"""Every test runs with its own empty home: config, state and data folders in tmp_path, working folder there too."""

import io
import threading

import pytest

from familiar import boards, context, log
from familiar.ui import PartUi


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("FAMILIAR_PROFILE", raising=False)
    monkeypatch.setattr(boards, "USB_DEVICES", tmp_path / "usb")  # never the devices of this computer
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return tmp_path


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


@pytest.fixture
def stlink(home):
    """stlink(place, serial): connect a board without a serial port, as Linux shows its USB device."""
    def connect(place="3-6.4", serial="PROBE-1"):
        folder = home / "usb" / place
        folder.mkdir(parents=True)
        for name, text in (("idVendor", "0483"), ("idProduct", "3748"), ("serial", serial),
                           ("manufacturer", "STMicroelectronics")):
            (folder / name).write_text(text + "\n")
        return folder

    return connect


@pytest.fixture
def open_ctx(home):
    """open_ctx(*answers): the Context of a run in the working folder, with a FakeUi; its log is closed after."""
    opened = []

    def make(*answers):
        ctx = context.open_context(context.Options(), environ={}, cwd=home / "work")
        ctx.ui = FakeUi(answers)
        opened.append(ctx)
        return ctx

    yield make
    for ctx in opened:
        log.close(ctx.log)
