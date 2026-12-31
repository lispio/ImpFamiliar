# SPDX-License-Identifier: Apache-2.0
"""The fixtures of the TUI tests: the boards of a lab, the projects to run, what a board writes to the monitor."""

import dataclasses

import pytest

from familiar.boards import inventory, monitor as serial_monitor, ports, usb
from familiar.config import profiles, trust

from data import CH, ESP, ESP_ID, PIPELINES, ROLES_PROJECT, RUNS, USB
from fakes import FakeSerial


@pytest.fixture
def lab(monkeypatch, home):
    """The project of the run tests; desk (role nexus) and an unknown board connected, old not; small is built. The list
    is what is connected: a test adds to it and takes from it, as a person plugs and unplugs."""
    (home / "work" / "familiar.toml").write_text(ROLES_PROJECT)
    found = [ESP, CH]
    monkeypatch.setattr(usb, "scan", lambda: list(found))
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID),
                    "old": inventory.Board("old", "esp32c6-usb", "AA:BB:CC:00:00:09")})
    profiles.ensure_default()
    profiles.set_role("default", "desk", "nexus")
    (home / "work" / "build" / "small").mkdir(parents=True)
    (home / "work" / "build" / "small" / "image.bin").write_bytes(b"x" * 2**20)
    return found


@pytest.fixture
def linked(lab):
    """desk with a linked device, both connected; the cursor is on the table."""
    inventory.save({"desk": inventory.Board("desk", "esp32c6-usb", ESP_ID, port_names={"usb/00": "logs"},
                                            links=(inventory.Link("usb", "303a", "4001", "USB-1"),))})
    lab[:] = [dataclasses.replace(ESP, interface="00"), USB]
    return lab


@pytest.fixture
def runs(lab, home):
    """The project of lab with commands that write, fail and last, trusted already; desk is highlighted first."""
    path = home / "work" / "familiar.toml"
    path.write_text(RUNS)
    trust.trust("default", path)
    return home / "work"


@pytest.fixture
def board_writes(monkeypatch, lab):
    """board_writes(*pieces): what desk writes to the monitor; the fake port is returned."""
    def make(*pieces):
        port = FakeSerial(pieces)
        monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: port)
        return port
    return make


@pytest.fixture
def pipelines(runs):
    """The project of runs with the pipelines of PIPELINES in a file of their own, both files trusted already."""
    path = runs / "familiar.toml"
    text = RUNS.replace('format = "v1"\n', 'format = "v1"\n\n[project]\npipelines = "pipelines.toml"\n', 1)
    assert text != RUNS
    path.write_text(text)
    (runs / "pipelines.toml").write_text(PIPELINES)
    trust.trust("default", path)
    trust.trust("default", runs / "pipelines.toml")
    return runs
