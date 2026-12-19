# SPDX-License-Identifier: Apache-2.0
"""Choosing a board, commands on a board, the port in use, the monitor. Ports are put in place of the real ones;
flashing and resetting real boards is a manual test."""

import io
import re
import threading
import time

import pytest
import serial

from conftest import FakeUi
from familiar import ask, boards, log, monitor, paths, pick, ports, profiles, project
from familiar.cli import main
from familiar.errors import EXIT_FAILED, EXIT_OK, EXIT_STOPPED, EXIT_USAGE, ConfigError, FamiliarError, UsageError

ESP_ID = "AA:BB:CC:00:00:01"
ESP = boards.Port("/dev/ttyACM0", "303a", "1001", ESP_ID, "Espressif")
ESP2 = boards.Port("/dev/ttyACM1", "303a", "1001", "AA:BB:CC:00:00:02", "Espressif")
CH = boards.Port("/dev/ttyUSB0", "1a86", "7523", None, "QinHeng")
# One board with three ports: the J-Link of a Nordic board. Its serial number is the same on every port.
JLINK = [boards.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", interface, "3-6.2")
         for n, interface in ((3, "00"), (4, "02"), (5, "04"))]

LAB = """\
[familiar]
format = "v1"

[[types]]
name = "esp"
vid = "303a"
pid = "1001"
id = "usb-serial"

[[types]]
name = "ch340"
vid = "1a86"
pid = "7523"
id = "ask"

[[roles]]
name = "nexus"

[[roles]]
name = "il-th1"

[[variants.app]]
name = "hub"
role = "nexus"

[[variants.app]]
name = "node"
role = "il-th1"

[[commands]]
name = "flash"
variant = "app"
board = true
interrupts = "The board restarts."
run = ["echo", "flash {app.name} to {port} ({board}, {role})"]

[[commands]]
name = "plain"
run = ["echo", "plain"]
"""


@pytest.fixture
def lab(home, monkeypatch):
    """The project; desk (nexus), shelf (il-th1) and old (nexus, it does not present itself) in the collection. The
    list is what is connected, nothing at first: a test adds to it."""
    (home / "work" / "familiar.toml").write_text(LAB)
    profiles.ensure_default()
    boards.save({"desk": boards.Board("desk", "esp", ESP_ID),
                 "shelf": boards.Board("shelf", "esp", "AA:BB:CC:00:00:02"),
                 "old": boards.Board("old", "ch340", "11:22:33:44:55:66")})
    profiles.set_role("default", "desk", "nexus")
    profiles.set_role("default", "shelf", "il-th1")
    profiles.set_role("default", "old", "nexus")
    connected = []
    monkeypatch.setattr(boards, "scan", lambda: list(connected))
    monkeypatch.setattr(ports, "holders", lambda device: [])
    return connected


def project_of(home):
    from familiar import project
    return project.load(home / "work" / "familiar.toml")


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


# --- choosing a board -------------------------------------------------------------------------------------------

def test_the_only_board_is_taken_without_a_question(lab, home):
    lab.append(ESP)
    target = pick.pick("default", project_of(home))
    assert (target.board.name, target.role, target.port) == ("desk", "nexus", ESP)
    assert target.describe() == "desk (role nexus)"
    assert target.values() == {"port": "/dev/ttyACM0", "board": "desk", "role": "nexus", "probe": ESP_ID}
    assert target.values(shown=True)["probe"] == "{probe}"  # an identifier: not for the screen


def test_several_boards_need_a_choice(lab, home):
    lab += [ESP, ESP2]
    with pytest.raises(UsageError, match="choose it with --board NAME or --port PORT"):
        pick.pick("default", project_of(home))
    assert pick.pick("default", project_of(home), board_name="shelf").board.name == "shelf"
    assert pick.pick("default", project_of(home), role="nexus").board.name == "desk"
    assert pick.pick("default", project_of(home), device="/dev/ttyACM1").board.name == "shelf"


def test_a_board_with_several_ports_is_one_choice_and_its_port_is_asked_only_when_it_matters(lab, home):
    boards.save(boards.load() | {"nordic": boards.Board("nordic", "nrf", JLINK[0].serial)})
    lab += JLINK
    assert pick.pick("default", project_of(home)).board.name == "nordic"  # no question: one board
    with pytest.raises(UsageError, match="choose it with --port PORT"):
        pick.pick("default", project_of(home), one_port=True)
    ui = FakeUi([2])
    assert pick.pick("default", project_of(home), ui=ui, one_port=True).port == JLINK[2]
    assert ui.asked == [("Which port of nordic?", [f"port {p.interface}: {p.device}" for p in JLINK])]
    target = pick.pick("default", project_of(home), device="/dev/ttyACM4", one_port=True)
    assert (target.board.name, target.port) == ("nordic", JLINK[1])


def test_the_port_set_for_the_monitor_is_taken_and_another_by_its_number_or_name(lab, home):
    boards.save(boards.load() | {"nordic": boards.Board("nordic", "nrf", JLINK[0].serial, monitor_port="04",
                                                        port_names={"02": "radio"})})
    lab += [ESP, *JLINK]

    def chosen(**options):
        return pick.pick("default", project_of(home), one_port=True, **options).port
    assert chosen(board_name="nordic") == JLINK[2]
    assert chosen(board_name="nordic", device="00") == chosen(board_name="nordic", device="0") == JLINK[0]
    assert chosen(device="radio") == JLINK[1]  # only this board has it
    assert chosen(device="/dev/ttyACM3") == JLINK[0]
    with pytest.raises(UsageError, match="no USB serial port logs now"):
        chosen(device="logs")
    lab.remove(JLINK[2])
    with pytest.raises(UsageError, match=r"port 04 of nordic, set for the monitor, is not there now "
                                         r"\(its ports: 00, 02\)"):
        chosen(board_name="nordic")


def test_only_a_command_with_the_port_in_it_needs_one(lab, home):
    commands = project_of(home).commands
    assert project.uses(commands["flash"], "port") and not project.uses(commands["plain"], "port")


PROBES = LAB + '''
[[types]]
name = "stm"
vid = "0483"
pid = "3748"
id = "usb-serial"
serial_port = false

[[commands]]
name = "swd"
board = true
run = ["echo", "flash with", "{probe}"]

[[commands]]
name = "any"
board = true
run = ["echo", "flash the first one found"]
'''


@pytest.fixture
def probes(lab, home, stlink):
    """Two boards without a serial port in the collection: disco, connected; nucleo: connect it with stlink."""
    (home / "work" / "familiar.toml").write_text(PROBES)
    boards.save(boards.load() | {"disco": boards.Board("disco", "stm", "PROBE-1"),
                                 "nucleo": boards.Board("nucleo", "stm", "PROBE-2")})
    stlink()
    return lab


def test_the_probe_is_given_to_the_command_and_not_shown_or_logged(probes, capfd):
    code, out, err = cli(capfd, "run", "swd", "--board", "disco", "--yes")
    assert code == EXIT_OK and "flash with PROBE-1" in out
    assert "PROBE-1" not in log.path_of("default").read_text()
    out = cli(capfd, "run", "swd", "--board", "disco", "--dry-run")[1]
    assert "{probe}" in out and "PROBE-1" not in out


def test_a_command_that_needs_the_port_does_not_take_a_board_without_one(probes, capfd):
    probes.append(ESP)
    out = cli(capfd, "run", "flash", "hub", "--yes")[1]
    assert "to /dev/ttyACM0 (desk, nexus)" in out  # no question which board: only one has a port
    code, out, err = cli(capfd, "run", "flash", "hub", "--board", "disco", "--yes")
    assert code == EXIT_USAGE and "disco has no serial port" in err


def test_a_command_that_does_not_say_its_board_asks_when_another_probe_is_there(probes, capfd, stlink):
    assert cli(capfd, "run", "any", "--board", "disco", "--yes")[2].count("same USB maker") == 0  # only one probe
    stlink("3-1", "PROBE-2")
    code, out, err = cli(capfd, "run", "any", "--board", "disco")
    assert code == EXIT_USAGE and "'any' does not say which board it works on" in err and "(nucleo)" in err
    assert "flash the first" not in out
    assert "flash the first" in cli(capfd, "run", "any", "--board", "disco", "--yes")[1]
    assert "same USB maker" not in cli(capfd, "run", "swd", "--board", "disco", "--yes")[2]  # {probe} says which


@pytest.fixture
def uart(probes):
    """disco with an adapter linked with it: the only port it has."""
    boards.save({"disco": boards.Board("disco", "stm", "PROBE-1", links=(boards.Link("uart", "1a86", "7523"),))})
    probes.append(CH)
    return probes


def test_the_probe_is_of_the_main_device_and_the_port_of_the_linked_one(uart, capfd):
    for which in (("--board", "disco"), ("--port", "uart/00"), ("--port", "/dev/ttyUSB0"), ("--port", "usb:3-6.4")):
        assert "flash with PROBE-1" in cli(capfd, "run", "swd", *which, "--yes")[1]
        assert "to /dev/ttyUSB0 (disco" in cli(capfd, "run", "flash", "hub", *which, "--yes")[1]


def test_without_the_main_device_there_is_no_probe(uart, home, capfd):
    (home / "usb" / "3-6.4").rename(home / "gone")
    code, out, err = cli(capfd, "run", "swd", "--board", "disco", "--yes")
    assert code == EXIT_USAGE and "the main USB device of disco is not connected, only 'uart'" in err
    assert "it may work on another board" in cli(capfd, "run", "any", "--board", "disco", "--yes")[2]
    code, out, err = cli(capfd, "run", "any", "--board", "disco")
    assert code == EXIT_USAGE and "flash the first" not in out


def test_a_linked_device_is_not_another_board_of_the_same_maker(probes, capfd):
    same_maker = boards.Port("/dev/ttyACM6", "0483", "374b", "VCP-1", "STMicroelectronics")
    link = boards.Link("vcp", "0483", "374b", "VCP-1")
    boards.save({"disco": boards.Board("disco", "stm", "PROBE-1", links=(link,))})
    probes.append(same_maker)
    assert "same USB maker" not in cli(capfd, "run", "any", "--board", "disco", "--yes")[2]


def test_a_probe_that_is_not_known_is_an_error(probes, capfd):
    probes.append(CH)  # it has no USB serial number
    code, out, err = cli(capfd, "run", "swd", "--board", "old", "--yes")
    assert code == EXIT_USAGE and "has no USB serial number, so {probe} of 'swd' is not known" in err


def test_nothing_fits(lab, home):
    lab.append(ESP2)
    with pytest.raises(UsageError, match=r"no connected board fits \(role nexus\)"):
        pick.pick("default", project_of(home), role="nexus")
    with pytest.raises(UsageError, match="no board 'nope' in the collection"):
        pick.pick("default", project_of(home), board_name="nope")
    with pytest.raises(UsageError, match="no USB serial port /dev/ttyUSB9 now"):
        pick.pick("default", project_of(home), device="/dev/ttyUSB9")


def test_an_extra_role_counts_only_with_extra(lab, home):
    profiles.set_extra_roles("default", "shelf", ["nexus"])  # shelf: role il-th1, extra role nexus
    lab.append(ESP2)
    with pytest.raises(UsageError, match=r"no connected board fits \(role nexus\); boards with nexus as an extra "
                                         r"role are chosen with --extra"):
        pick.pick("default", project_of(home), role="nexus")
    target = pick.pick("default", project_of(home), role="nexus", also_extra=True)
    assert (target.board.name, target.role, target.main, target.extra_roles) == ("shelf", "nexus", "il-th1", ("nexus",))
    assert target.describe() == "shelf (extra role nexus)"
    assert target.values() == {"port": "/dev/ttyACM1", "board": "shelf", "role": "nexus",
                               "probe": "AA:BB:CC:00:00:02"}
    assert pick.pick("default", project_of(home)).describe() == "shelf (role il-th1)"  # without --role: the main one
    lab.append(ESP)
    assert pick.pick("default", project_of(home), role="nexus").board.name == "desk"  # only its own role
    with pytest.raises(UsageError, match="choose it with --board NAME or --port PORT"):
        pick.pick("default", project_of(home), role="nexus", also_extra=True)  # desk and shelf both fit


def test_extra_goes_with_role_and_only_on_a_board(lab, capfd):
    code, out, err = cli(capfd, "board", "monitor", "--extra")
    assert code == EXIT_USAGE and "--extra goes with --role" in err
    code, out, err = cli(capfd, "run", "plain", "--role", "nexus", "--extra")
    assert code == EXIT_USAGE and "does not work on a board (--role, --extra)" in err


def test_a_board_not_in_the_collection(lab, home):
    unknown = boards.Port("/dev/ttyACM5", "303a", "1001", "AA:BB:CC:00:00:09", "Espressif")
    lab.append(unknown)
    target = pick.pick("default", project_of(home))
    assert target.board is None and target.describe() == "unknown board on /dev/ttyACM5 (Espressif)"
    assert target.values() == {"port": "/dev/ttyACM5", "board": "", "role": "", "probe": "AA:BB:CC:00:00:09"}


def test_a_board_that_does_not_present_itself_is_asked_for_unless_named(lab, home):
    lab.append(CH)
    with pytest.raises(UsageError, match="Which board"):
        pick.pick("default", project_of(home))
    with pytest.raises(UsageError, match="Which board"):  # role nexus fits old, but it may be another board
        pick.pick("default", project_of(home), role="nexus")
    target = pick.pick("default", project_of(home), board_name="old")
    assert (target.board.name, target.port) == ("old", CH)


def test_the_question_lists_the_boards_and_the_answer_counts(lab, home, monkeypatch):
    lab.append(CH)
    asked = {}

    def choose(question, options, hint):
        asked["options"] = options
        return 0
    monkeypatch.setattr(ask, "choose", choose)
    assert pick.pick("default", project_of(home)).board.name == "old"
    assert asked["options"] == ["old on /dev/ttyUSB0, role nexus (it does not present itself)",
                                "a board not in the collection on /dev/ttyUSB0 (it does not present itself)"]


# --- commands on a board ----------------------------------------------------------------------------------------

def test_dry_run_shows_the_board_and_its_values(capfd, lab):
    lab.append(ESP)
    code, out, err = cli(capfd, "run", "flash", "hub", "--dry-run")
    assert code == EXIT_OK and "(board: desk (role nexus))" in out
    assert "echo 'flash hub to /dev/ttyACM0 (desk, nexus)'" in out


def test_a_command_that_interrupts_a_board_asks_first(capfd, lab, home):
    lab.append(ESP)
    assert cli(capfd, "config", "trust", "--yes")[0] == EXIT_OK
    code, out, err = cli(capfd, "run", "flash", "hub")
    assert code == EXIT_USAGE and "familiar: desk (role nexus): The board restarts." in err and "add --yes" in err
    assert "flash hub to" not in out
    code, out, err = cli(capfd, "run", "flash", "hub", "--yes")
    assert code == EXIT_OK and out == "flash hub to /dev/ttyACM0 (desk, nexus)\n"
    text = log.path_of("default").read_text()
    assert "user action: flash hub on desk (role nexus)" in text and ESP_ID not in text


def test_a_build_for_another_role_is_a_warning(capfd, lab):
    lab.append(ESP)
    code, out, err = cli(capfd, "run", "flash", "node", "--yes")
    assert code == EXIT_OK and "The build node is for il-th1, this board is nexus." in err


def test_board_options_only_for_board_commands(capfd, lab):
    lab.append(ESP)
    code, out, err = cli(capfd, "run", "plain", "--board", "desk", "--yes")
    assert code == EXIT_USAGE and "command 'plain' does not work on a board (--board)" in err


def test_a_port_used_by_another_program_is_refused(capfd, lab, monkeypatch):
    lab.append(ESP)
    monkeypatch.setattr(ports, "holders", lambda device: [ports.Holder(123, "screen", False)])
    code, out, err = cli(capfd, "run", "flash", "hub", "--yes")
    assert code == EXIT_FAILED and "port /dev/ttyACM0 is in use by screen (PID 123): close it first" in err
    assert "flash hub to" not in out


def test_a_familiar_monitor_on_the_port_is_stopped_after_a_yes(capfd, lab, monkeypatch):
    lab.append(ESP)
    stopped = []
    monkeypatch.setattr(ports, "holders", lambda device: [ports.Holder(77, "familiar", True)])
    monkeypatch.setattr(ports, "stop", lambda holder: stopped.append(holder.pid) or True)
    code, out, err = cli(capfd, "run", "flash", "hub", "--yes")
    assert code == EXIT_OK and "used by a familiar monitor (PID 77)" in err and stopped == [77]
    assert "familiar monitor of desk (role nexus) stopped" in log.path_of("default").read_text()


@pytest.mark.parametrize("text, message", [
    ('[[commands]]\nname = "x"\nrun = ["echo", "{port}"]\n', "{port} is for the steps of a command with board"),
    ('[[commands]]\nname = "x"\nboard = true\nneeds = "{port}"\nrun = ["true"]\n', "{port} is for the steps"),
    ('[[commands]]\nname = "x"\ninterrupts = "y"\nrun = ["true"]\n', "interrupts is for a command with board"),
    ('[[roles]]\nname = "nexus"\n[[variants.app]]\nname = "a"\nrole = "nexsu"\n', "no role 'nexsu'"),
])
def test_board_keys_are_checked(home, text, message):
    from familiar import project
    path = home / "work" / "familiar.toml"
    path.write_text('[familiar]\nformat = "v1"\n' + text)
    with pytest.raises(ConfigError) as e:
        project.load(path)
    assert message in str(e.value)


# --- the port in use --------------------------------------------------------------------------------------------

def test_holders_are_found_in_proc(tmp_path):
    device = tmp_path / "ttyACM0"
    device.write_text("")
    proc = tmp_path / "proc"
    for pid, comm, cmdline in ((123, "screen", ["screen", str(device)]),
                               (124, "familiar", ["/usr/bin/python3", "/home/u/.venv/bin/familiar", "board",
                                                  "monitor"]),
                               (125, "bash", ["bash"])):
        (proc / str(pid) / "fd").mkdir(parents=True)
        (proc / str(pid) / "comm").write_text(comm + "\n")
        (proc / str(pid) / "cmdline").write_bytes("\0".join(cmdline).encode() + b"\0")
        if pid != 125:
            (proc / str(pid) / "fd" / "3").symlink_to(device)
    (proc / "self").mkdir()
    found = ports.holders(str(device), proc)
    assert sorted(found, key=lambda h: h.pid) == [ports.Holder(123, "screen", False),
                                                  ports.Holder(124, "familiar", True)]


# --- the monitor ------------------------------------------------------------------------------------------------

def loop_port(data):
    port = serial.serial_for_url("loop://", timeout=0.05)
    port.write(data)
    return port


def test_monitor_shows_what_comes_and_saves_lines_with_the_time():
    out, save = io.BytesIO(), io.BytesIO()
    status = monitor.run(loop_port(b"hello\nwor"), out, save, duration=0.3)
    assert status == "stopped" and out.getvalue() == b"hello\nwor"
    stamped = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d (.*)")
    assert [stamped.fullmatch(line)[1] for line in save.getvalue().decode().splitlines()] == ["hello", "wor"]


def test_a_stop_from_the_view_ends_the_monitor():
    stop = threading.Event()
    threading.Timer(0.2, stop.set).start()
    started = time.monotonic()
    assert monitor.run(loop_port(b"hello\n"), io.BytesIO(), stop=stop) == "interrupted"
    assert time.monotonic() - started < 5


def test_monitor_ends_when_the_board_goes_away():
    class Gone:
        def read(self, size):
            raise serial.SerialException("device disconnected")
    assert monitor.run(Gone(), io.BytesIO()) == "disconnected"


def test_a_port_that_cannot_be_opened():
    with pytest.raises(FamiliarError, match="/dev/no-such-port cannot be opened"):
        monitor.open_port("/dev/no-such-port", 115200)


def test_board_monitor_command(capfd, lab, monkeypatch):
    lab.append(ESP)
    opened = {}

    def open_port(device, baud):
        opened.update(device=device, baud=baud)
        return loop_port(b"boot\n")
    monkeypatch.setattr(monitor, "open_port", open_port)
    code, out, err = cli(capfd, "board", "monitor", "--baud", "9600", "--save", "--duration", "1s")
    assert code == EXIT_STOPPED and out == "boot\n" and opened == {"device": "/dev/ttyACM0", "baud": 9600}
    assert "monitor of desk (role nexus) on /dev/ttyACM0, 9600 baud" in err
    [saved] = (paths.data_dir() / "default").iterdir()
    assert saved.name.startswith("monitor-desk-") and saved.read_text().endswith(" boot\n")
    text = log.path_of("default").read_text()
    assert "monitor: desk (role nexus): stopped after 1s" in text and ESP_ID not in text


def test_board_monitor_with_reconnect_fails_when_the_board_does_not_come_back(capfd, lab, monkeypatch):
    class Gone:
        def read(self, size):
            lab.clear()
            raise serial.SerialException("device disconnected")

        def close(self):
            pass

    lab.append(ESP)
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: Gone())
    code, out, err = cli(capfd, "board", "monitor", "--reconnect", "1s")
    assert code == EXIT_FAILED and "desk (role nexus) did not come back within 1s" in err
    lab.append(ESP)
    code, out, err = cli(capfd, "board", "monitor")  # without it: as soon as the board goes away
    assert code == EXIT_FAILED and "desk (role nexus) went away (disconnected)" in err
    assert cli(capfd, "board", "monitor", "--reconnect", "soon")[0] == EXIT_USAGE


def test_board_monitor_without_a_board(capfd, lab):
    code, out, err = cli(capfd, "board", "monitor")
    assert code == EXIT_USAGE and "no connected board fits (any board)" in err


def test_board_monitor_warns_about_a_save_without_an_end(capfd, lab, monkeypatch):
    lab.append(ESP)
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: loop_port(b""))
    monkeypatch.setattr(monitor, "run", lambda *args: "interrupted")
    code, out, err = cli(capfd, "board", "monitor", "--save")
    assert code == 130 and "the file grows until you stop it (Ctrl+C)" in err


# --- the monitor with a reset -----------------------------------------------------------------------------------

def with_resets(home):
    text = LAB.replace('id = "usb-serial"\n', 'id = "usb-serial"\nreset = "rts"\n').replace(
        'id = "ask"\n', 'id = "ask"\nreset = ["echo", "reset {port}"]\n')
    (home / "work" / "familiar.toml").write_text(text)


def test_the_monitor_never_resets_without_reset(capfd, lab, monkeypatch):
    lab.append(ESP)
    resets = []
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: loop_port(b""))
    monkeypatch.setattr(monitor, "reset_rts", lambda port: resets.append(port))
    assert cli(capfd, "board", "monitor", "--duration", "1s")[0] == EXIT_STOPPED and resets == []


def test_reset_with_rts_after_the_port_is_open(capfd, lab, home, monkeypatch):
    with_resets(home)
    lab.append(ESP)
    order = []
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: order.append("open") or loop_port(b""))
    monkeypatch.setattr(monitor, "reset_rts", lambda port: order.append("reset"))
    code, out, err = cli(capfd, "board", "monitor", "--reset", "--duration", "1s")
    assert code == EXIT_USAGE and "familiar restarts the board right after it opens the port" in err
    assert "add --yes" in err and order == []
    assert cli(capfd, "board", "monitor", "--reset", "--yes", "--duration", "1s")[0] == EXIT_STOPPED
    assert order == ["open", "reset"]
    text = log.path_of("default").read_text()
    assert "user action: reset of desk (role nexus) for the monitor" in text and ESP_ID not in text


def test_reset_with_a_command_before_the_port_is_open(capfd, lab, home, monkeypatch):
    with_resets(home)
    lab.append(CH)
    opened = []
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: opened.append(device) or loop_port(b""))
    code, out, err = cli(capfd, "board", "monitor", "--board", "old", "--reset", "--yes", "--duration", "1s")
    assert code == EXIT_STOPPED and out == "reset /dev/ttyUSB0\n" and opened == ["/dev/ttyUSB0"]
    assert "familiar restarts the board with echo 'reset {port}' before it opens the port" in err


def test_a_failed_reset_starts_no_monitor(capfd, lab, home, monkeypatch):
    (home / "work" / "familiar.toml").write_text(LAB.replace('id = "ask"\n', 'id = "ask"\nreset = ["false"]\n'))
    lab.append(CH)
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: pytest.fail("the port was opened"))
    code, out, err = cli(capfd, "board", "monitor", "--board", "old", "--reset", "--yes")
    assert code == EXIT_FAILED and "the reset of old (role nexus) failed: the monitor was not started" in err


def test_reset_needs_a_type_that_says_how(capfd, lab, monkeypatch):
    lab.append(ESP)
    monkeypatch.setattr(monitor, "open_port", lambda device, baud: pytest.fail("the port was opened"))
    code, out, err = cli(capfd, "board", "monitor", "--reset", "--yes")
    assert code == EXIT_USAGE and "board type 'esp' has no reset, so familiar does not restart it" in err


def test_the_port_is_opened_and_then_rts_goes_off_before_dtr(monkeypatch):
    changes = []

    class Port:
        def __setattr__(self, name, value):
            if name in ("rts", "dtr"):
                changes.append((name, value))

        def open(self):
            changes.append("open")  # Linux turns DTR and RTS on here
    monkeypatch.setattr(serial, "serial_for_url", lambda device, do_not_open: Port())
    monitor.open_port("/dev/ttyACM0", 115200)
    assert changes == ["open", ("rts", False), ("dtr", False)]  # never DTR off with RTS on: the reset of ESP32


def test_reset_rts_pulses_the_line_with_dtr_off(monkeypatch):
    changes = []

    class Port:
        def __setattr__(self, name, value):
            changes.append((name, value))
    monkeypatch.setattr(monitor.time, "sleep", lambda s: changes.append(("sleep", s)))
    monitor.reset_rts(Port())
    assert changes == [("dtr", False), ("rts", True), ("sleep", monitor.RESET_PULSE_S), ("rts", False)]
