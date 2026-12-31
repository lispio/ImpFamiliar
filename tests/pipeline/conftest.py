# SPDX-License-Identifier: Apache-2.0
"""The fixtures of the pipeline tests: the boards of the lab, and the monitor without a real port."""

import pytest

from familiar.boards import inventory, monitor as serial_monitor, ports, usb
from familiar.config import profiles

from pipeline_helpers import DESK, FULL, LAB, SHELF


@pytest.fixture
def lab(home, monkeypatch):
    """The project; desk (node) connected, shelf (node) not; old has no role and does not present itself."""
    work = home / "work"
    (work / "familiar.toml").write_text(LAB)
    (work / "pipelines.toml").write_text(FULL)
    (work / "scripts").mkdir()
    (work / "scripts" / "report.py").write_text("# makes a report\nimport pathlib, sys\n"
                                                "pathlib.Path('report.txt').write_text('\\n'.join(sys.argv[1:]))\n")
    connected = [DESK]
    monkeypatch.setattr(usb, "scan", lambda: list(connected))
    monkeypatch.setattr(ports, "holders", lambda device: [])
    inventory.save({"desk": inventory.Board("desk", "esp", DESK.serial, ""),
                    "shelf": inventory.Board("shelf", "esp", SHELF.serial, ""),
                    "old": inventory.Board("old", "uart", "AA:00:00:00:00:03", "")})
    profiles.ensure_default()
    profiles.set_role("default", "desk", "node")
    profiles.set_role("default", "shelf", "node")
    return connected


@pytest.fixture
def two(lab):
    """desk (node) and shelf (hub), both connected."""
    lab.append(SHELF)
    profiles.set_role("default", "shelf", "hub")
    return lab


@pytest.fixture
def serial(lab, monkeypatch):
    """The monitor without a real port: it writes one line and ends as status says; opened: the ports, in order."""
    class Opened:
        def close(self):
            pass

    class Serial:
        status = "stopped"
        opened = []

    def run(port, out, save, duration, stop, pause):
        if save:
            save.write(b"a line\n")
        return Serial.status

    Serial.opened = []
    monkeypatch.setattr(serial_monitor, "open_port", lambda device, baud: Serial.opened.append(device) or Opened())
    monkeypatch.setattr(serial_monitor, "reset_rts", lambda port: Serial.opened.append("reset"))
    monkeypatch.setattr(serial_monitor, "run", run)
    return Serial
