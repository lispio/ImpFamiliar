# SPDX-License-Identifier: Apache-2.0
"""Every test runs with its own empty home: config, state and data folders in tmp_path, working folder there too."""

import pytest

from familiar.boards import usb
from familiar.common import log
from familiar.utils import context

from fakes import FakeUi


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("FAMILIAR_PROFILE", raising=False)
    monkeypatch.setattr(usb, "USB_DEVICES", tmp_path / "usb")  # never the devices of this computer
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return tmp_path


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
