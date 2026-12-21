# SPDX-License-Identifier: Apache-2.0
"""Boards with ports put in place of the real ones; recognising real boards is a manual test."""

import dataclasses
import json
import stat
import tomllib
from types import SimpleNamespace

import pytest
from serial.tools import list_ports

from familiar import boards, log, profiles
from familiar import ports as familiar_ports
from familiar.cli import main
from familiar.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE, ConfigError

ESP_ID = "AA:BB:CC:00:00:01"
ESP = boards.Port("/dev/ttyACM0", "303a", "1001", ESP_ID, "Espressif")
ESP2 = boards.Port("/dev/ttyACM1", "303a", "1001", "AA:BB:CC:00:00:02", "Espressif")
CH = boards.Port("/dev/ttyUSB0", "1a86", "7523", None, "QinHeng")
# One board with three ports: the J-Link of a Nordic board. Its serial number is the same on every port.
JLINK = [boards.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", interface, "3-6.2")
         for n, interface in ((3, "00"), (4, "02"), (5, "04"))]

TYPES = """\
[familiar]
format = "v1"

[[types]]
name = "esp32c6-usb"
help = "ESP32-C6, built-in USB"
vid = "303A"
pid = "1001"
id = "usb-serial"

[[types]]
name = "ch340"
vid = "1a86"
pid = "7523"
id = "ask"
id_hint = "esptool.py --port {port} read_mac"
read_id = ["echo", "MAC on {port}"]
"""

HEAD = '[familiar]\nformat = "v1"\n'


@pytest.fixture
def ports(monkeypatch):
    """The list is what is connected, nothing at first: a test adds to it."""
    connected = []
    monkeypatch.setattr(boards, "scan", lambda: list(connected))
    return connected


@pytest.fixture
def types_file(home):
    path = boards.types_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TYPES)
    return path


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def type_error(text):
    with pytest.raises(ConfigError) as e:
        boards.parse_types("t.toml", tomllib.loads(text)["types"], "user")
    return str(e.value)


# --- types, collection, matching ----------------------------------------------------------------------------------

def test_types_are_read_with_lowercase_usb_ids(types_file):
    types = boards.all_types()
    assert (types["esp32c6-usb"].vid, types["esp32c6-usb"].source) == ("303a", "user")
    assert types["ch340"].read_id == ("echo", "MAC on {port}") and types["ch340"].read_id_resets
    assert types["ch340"].reset is None


def test_reset_of_a_type(home):
    path = home / "types.toml"
    path.write_text('[[types]]\nname = "a"\nvid = "303a"\npid = "1001"\nid = "ask"\nreset = "rts"\n'
                    '[[types]]\nname = "b"\nvid = "303a"\npid = "1002"\nid = "ask"\nreset = ["reboot", "{port}"]\n')
    types = boards.parse_types(path, tomllib.loads(path.read_text())["types"], "user")
    assert (types["a"].reset, types["b"].reset) == ("rts", ("reboot", "{port}"))


@pytest.mark.parametrize("entry, message", [
    ('name = "x"\npid = "1001"\nid = "ask"', "vid is required: 4 hex digits"),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "mac"', 'id is required: "usb-serial"'),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nread_id = ["x", "{baud}"]', "unknown value {baud}"),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nrestart = true', "unknown key 'restart'"),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nreset = true', 'reset must be "rts" or a list'),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nreset = "dtr"', 'reset is "rts" or a list of arguments'),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nreset = []', 'reset is "rts" or a list of arguments'),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nreset = ["r", "{board}"]', "reset: unknown value {board}"),
    ('name = "x"\nvid = "303a"\npid = "1001"\nid = "ask"\nread_id_resets = "no"', "must be true or false"),
])
def test_type_errors(entry, message):
    assert message in type_error(f"[[types]]\n{entry}\n")


def test_project_types_join_the_users_but_not_under_the_same_name(types_file, home):
    from familiar import project
    path = home / "work" / "familiar.toml"
    path.write_text(HEAD + '[[types]]\nname = "xiao"\nvid = "303a"\npid = "1001"\nid = "usb-serial"\n')
    types = boards.all_types(project.load(path))
    assert types["xiao"].source == "project" and "ch340" in types
    path.write_text(HEAD + '[[types]]\nname = "ch340"\nvid = "1a86"\npid = "7523"\nid = "ask"\n')
    with pytest.raises(ConfigError, match="type 'ch340' is defined in .* too"):
        boards.all_types(project.load(path))


def test_collection_is_saved_privately_and_read_back():
    collection = {"desk": boards.Board("desk", "esp32c6-usb", ESP_ID)}
    boards.save(collection)
    assert boards.load() == collection
    assert stat.S_IMODE(boards.boards_path().stat().st_mode) == 0o600


def test_a_note_is_saved_with_its_letters_and_read_back():
    collection = {"desk": boards.Board("desk", "esp32c6-usb", ESP_ID, 'luźne gniazdo "USB" \\ stare')}
    boards.save(collection)
    assert boards.load() == collection
    assert 'note = "luźne gniazdo \\"USB\\" \\\\ stare"' in boards.boards_path().read_text()


@pytest.mark.parametrize("note, error", [
    ('"one\\ntwo"', "a note is one line of text, without control characters"),
    ('"a\\tb"', "a note is one line of text, without control characters"),
    (f'"{"x" * 201}"', "a note has at most 200 characters \\(this one: 201\\)"),
    ("1", "note must be a string"),
])
def test_a_note_in_the_file_is_checked(note, error):
    boards.boards_path().parent.mkdir(parents=True, exist_ok=True)
    boards.boards_path().write_text(HEAD + f'[[boards]]\nname = "a"\ntype = "t"\nid = "{ESP_ID}"\nnote = {note}\n')
    with pytest.raises(ConfigError, match=f"board 'a': {error}"):
        boards.load()


@pytest.mark.parametrize("entry, error", [
    ('type = "t"\nid = "x"', "boards entry 1: name is required"),
    ('name = "a b"\ntype = "t"\nid = "x"', "boards entry 1: name is required"),
    ('name = "a"\nid = "x"', "board 'a': type is required"),
    ('name = "a"\ntype = "t"', "board 'a': id is required"),
    ('name = "a"\ntype = "t"\nid = "x"\nrole = "hub"',
     "board 'a': unknown key 'role' (allowed: id, links, monitor_port, name, note, port_names, type)"),
])
def test_a_wrong_entry_of_the_collection_is_an_error_that_names_it(entry, error):
    boards.boards_path().parent.mkdir(parents=True, exist_ok=True)
    boards.boards_path().write_text(HEAD + f"[[boards]]\n{entry}\n")
    with pytest.raises(ConfigError) as e:
        boards.load()
    assert error in str(e.value)


def test_collection_refuses_the_same_id_twice():
    boards.boards_path().parent.mkdir(parents=True, exist_ok=True)
    boards.boards_path().write_text(HEAD + f'[[boards]]\nname = "a"\ntype = "t"\nid = "{ESP_ID}"\n'
                                    f'[[boards]]\nname = "b"\ntype = "t"\nid = "{ESP_ID.lower()}"\n')
    with pytest.raises(ConfigError, match="its id is used by another board too"):
        boards.load()


def test_matching(types_file):
    types = boards.all_types()
    collection = {"desk": boards.Board("desk", "esp32c6-usb", ESP_ID.lower()),
                  "old": boards.Board("old", "ch340", "11:22:33:44:55:66")}
    assert boards.board_of(ESP, collection).name == "desk"  # the case of an id does not matter
    assert boards.board_of(ESP2, collection) is None and boards.board_of(CH, collection) is None
    assert [t.name for t in boards.types_of(CH, types)] == ["ch340"]
    assert [b.name for b in boards.candidates(CH, collection, types)] == ["old"]


def test_the_ports_of_one_usb_device_are_one_board():
    assert boards.by_device([ESP, JLINK[2], JLINK[0], JLINK[1], CH]) == [(ESP,), tuple(JLINK), (CH,)]


@pytest.mark.parametrize("location, usb, interface", [("3-6.2:1.4", "3-6.2", "04"), ("3-6.2:1.10", "3-6.2", "0a"),
                                                      ("3-6.2", "3-6.2", ""), (None, "", "")])
def test_a_port_knows_its_usb_device_and_interface(monkeypatch, location, usb, interface):
    info = SimpleNamespace(device="/dev/ttyACM4", vid=0x1366, pid=0x1065, serial_number="1", manufacturer="SEGGER",
                           location=location)
    monkeypatch.setattr(list_ports, "comports", lambda: [info])
    [port] = boards.scan()
    assert (port.usb, port.interface, port.vid, port.pid) == (usb, interface, "1366", "1065")


def test_a_board_that_connects_again_gets_the_port_of_the_same_interface(ports):
    ports += [dataclasses.replace(p, device=device)
              for p, device in zip(JLINK, ("/dev/ttyACM8", "/dev/ttyACM6", "/dev/ttyACM7"))]
    assert boards.find_again(JLINK[2]).device == "/dev/ttyACM7"
    ports.pop()  # its port is not there yet: not another one of the board
    assert boards.find_again(JLINK[2]) is None


@pytest.mark.parametrize("name, looks", [("aa:bb:cc:dd:ee:ff", True), ("aabbccddeeff", True),
                                         ("board-58e6c5111da8", True), ("nexus-desk", False), ("th1-2", False)])
def test_names_that_look_like_identifiers(name, looks):
    assert boards.looks_like_id(name) == looks


def test_roles_in_a_profile_are_checked():
    profiles.ensure_default()
    profiles.path_of("default").write_text(HEAD + '[roles]\ndesk = "a role"\n')
    with pytest.raises(ConfigError, match=r"\[roles\] desk"):
        profiles.load("default")


# --- familiar board ---------------------------------------------------------------------------------------------

def test_list_shows_unknown_boards_and_how_to_add_them(capfd, ports, types_file):
    ports += [ESP, CH]
    code, out, err = cli(capfd, "board", "list")
    lines = out.splitlines()
    assert code == EXIT_OK
    assert lines[0] == (f"/dev/ttyACM0: unknown board (Espressif), type esp32c6-usb, id {ESP_ID}; "
                        "add it: familiar board add NAME --port /dev/ttyACM0")
    assert lines[1].startswith("/dev/ttyUSB0: unknown board (QinHeng), type ch340 (it does not present itself)")
    ports.clear()
    assert cli(capfd, "board", "list")[1].strip() == "no USB serial port connected"


def test_add_the_only_unknown_board_and_log_its_name_only(capfd, ports, types_file):
    ports += [ESP, CH]
    code, out, err = cli(capfd, "board", "add", "desk")
    assert code == EXIT_OK and "board 'desk' added (esp32c6-usb)" in out
    assert boards.load()["desk"] == boards.Board("desk", "esp32c6-usb", ESP_ID)
    assert cli(capfd, "board", "list")[1].splitlines()[0] == "/dev/ttyACM0: desk (esp32c6-usb)"
    text = log.path_of("default").read_text()
    assert "board added: desk (esp32c6-usb)" in text and ESP_ID not in text
    ports.append(ESP2)
    assert cli(capfd, "--debug", "board", "add", "desk2", "--port", "/dev/ttyACM1")[0] == EXIT_OK
    assert "AA:BB:CC:00:00:02" in log.path_of("default").read_text()


def test_add_needs_a_port_when_several_boards_are_unknown(capfd, ports, types_file):
    ports += [ESP, ESP2]
    code, out, err = cli(capfd, "board", "add", "desk")
    assert code == EXIT_USAGE and "several unknown boards connected: give --port" in err


def test_add_a_board_that_does_not_present_itself(capfd, ports, types_file):
    ports.append(CH)
    code, out, err = cli(capfd, "board", "add", "old", "--port", "/dev/ttyUSB0")
    assert code == EXIT_USAGE and "does not present itself" in err
    assert "esptool.py --port /dev/ttyUSB0 read_mac" in err and "familiar board identify" in err
    assert cli(capfd, "board", "add", "old", "--port", "/dev/ttyUSB0", "--id", "11:22:33:44:55:66")[0] == EXIT_OK
    assert "one of old, type ch340" in cli(capfd, "board", "list")[1]


def test_add_without_a_port_needs_a_type(capfd, ports, types_file):
    assert "give --type too" in cli(capfd, "board", "add", "old", "--id", "x1")[2]
    assert cli(capfd, "board", "add", "old", "--id", "x1", "--type", "ch340")[0] == EXIT_OK
    assert "no board type 'nope'" in cli(capfd, "board", "add", "x", "--id", "x2", "--type", "nope")[2]


def test_add_refuses_a_known_board_and_a_used_name(capfd, ports, types_file):
    ports.append(ESP)
    cli(capfd, "board", "add", "desk")
    assert "in the collection already, under another name" in cli(capfd, "board", "add", "x", "--port",
                                                                   "/dev/ttyACM0")[2]
    assert "'desk' is in the collection already" in cli(capfd, "board", "add", "desk", "--id", "x",
                                                         "--type", "ch340")[2]


def test_a_name_like_an_identifier_is_allowed_with_a_warning(capfd, ports, types_file):
    ports.append(ESP)
    code, out, err = cli(capfd, "board", "add", "aabbcc000001")
    assert code == EXIT_OK and "looks like an identifier" in err


def test_no_type_for_a_port(capfd, ports):
    ports.append(ESP)
    code, out, err = cli(capfd, "board", "add", "desk")
    assert code == EXIT_USAGE and "no board type for USB 303a:1001" in err


def test_roles_follow_rename_and_go_with_remove(capfd, ports, types_file):
    ports.append(ESP)
    cli(capfd, "board", "add", "desk")
    profiles.create("other")
    assert cli(capfd, "board", "role", "desk", "nexus")[0] == EXIT_OK
    assert cli(capfd, "--profile", "other", "board", "role", "desk", "probe")[0] == EXIT_OK
    assert cli(capfd, "board", "rename", "desk", "hub")[0] == EXIT_OK
    assert profiles.roles("default") == {"hub": "nexus"} and profiles.roles("other") == {"hub": "probe"}
    assert cli(capfd, "board", "list")[1].splitlines()[0] == "/dev/ttyACM0: hub (esp32c6-usb, role nexus)"
    code, out, err = cli(capfd, "board", "remove", "hub")
    assert code == EXIT_USAGE and "add --yes" in err and "hub" in boards.load()
    assert cli(capfd, "board", "remove", "hub", "--yes")[0] == EXIT_OK
    assert boards.load() == {} and profiles.roles("default") == {} and profiles.roles("other") == {}


def test_role_must_be_one_of_the_project(capfd, ports, types_file, home):
    ports.append(ESP)
    cli(capfd, "board", "add", "desk")
    (home / "work" / "familiar.toml").write_text(HEAD + '[[roles]]\nname = "nexus"\nhelp = "the hub"\n')
    code, out, err = cli(capfd, "board", "role", "desk", "nexsu")
    assert code == EXIT_USAGE and "no role 'nexsu' (roles: nexus); add it: familiar role add nexsu" in err
    assert cli(capfd, "board", "role", "desk", "nexus")[0] == EXIT_OK
    assert cli(capfd, "board", "role", "desk")[0] == EXIT_USAGE
    assert cli(capfd, "board", "role", "desk", "--clear")[0] == EXIT_OK
    assert profiles.roles("default") == {}
    assert "no board 'nope'" in cli(capfd, "board", "role", "nope", "nexus")[2]


def test_extra_roles_and_the_roles_from_the_command_line(capfd, ports, types_file):
    ports.append(ESP)
    cli(capfd, "board", "add", "desk")
    assert cli(capfd, "role", "list")[1].strip() == ("no roles: none defined (familiar role add NAME) and no board has "
                                                     "a role in profile default")
    code, out, err = cli(capfd, "board", "role", "desk", "--add-extra", "nexus")
    assert code == EXIT_USAGE and "has no role: give it a role first" in err
    assert cli(capfd, "board", "role", "desk", "node")[0] == EXIT_OK
    code, out, err = cli(capfd, "board", "role", "desk", "--add-extra", "nexus")
    assert code == EXIT_OK and out.strip() == "board 'desk' is node in profile default, extra roles: nexus"
    assert cli(capfd, "board", "list")[1].splitlines()[0] == "/dev/ttyACM0: desk (esp32c6-usb, role node +nexus)"
    assert cli(capfd, "role", "list")[1].strip() == ("nexus\n    extra role of: desk\n"
                                                     "node\n    role of: desk")
    rows = json.loads(cli(capfd, "--json", "role", "list")[1])
    assert rows[0] == {"name": "nexus", "help": None, "source": None, "allowed": True, "boards": [],
                       "extra_boards": ["desk"]}
    code, out, err = cli(capfd, "board", "role", "desk", "nexus", "--add-extra", "probe")
    assert code == EXIT_USAGE and "give one of: ROLE, --clear, --add-extra ROLE, --remove-extra ROLE" in err
    assert cli(capfd, "board", "role", "desk")[0] == EXIT_USAGE
    code, out, err = cli(capfd, "board", "role", "desk", "--clear")
    assert code == EXIT_USAGE and "remove them first: familiar board role desk --remove-extra ROLE" in err
    assert cli(capfd, "board", "role", "desk", "--remove-extra", "nexus")[1].strip() == (
        "board 'desk' is node in profile default")
    assert profiles.extra_roles("default") == {}


def test_roles_the_project_does_not_have_are_marked(capfd, ports, types_file, home):
    (home / "work" / "familiar.toml").write_text(HEAD + '[[roles]]\nname = "nexus"\nhelp = "the hub"\n')
    profiles.ensure_default()
    profiles.set_role("default", "old", "probe")
    assert cli(capfd, "role", "list")[1].strip() == (
        "nexus  the hub\n    from familiar.toml; no board has it\n"
        "probe  warning: not defined; add it: familiar role add probe\n    role of: old")


def test_roles_are_added_changed_and_removed_from_the_command_line(capfd, ports, types_file):
    ports.append(ESP)
    cli(capfd, "board", "add", "desk")
    code, out, err = cli(capfd, "role", "add", "hub", "the hub")
    assert code == EXIT_OK and out.strip() == ("role 'hub' added in profile default; give it to a board: "
                                               "familiar board role BOARD hub")
    assert cli(capfd, "role", "add", "spare")[0] == EXIT_OK
    assert cli(capfd, "role", "list")[1].strip() == ("hub    the hub\n    from profile default; no board has it\n"
                                                     "spare\n    from profile default; no board has it")
    assert cli(capfd, "role", "help", "spare", "now and then")[1].strip() == "role 'spare': now and then"
    assert cli(capfd, "board", "role", "desk", "hub")[0] == EXIT_OK
    code, out, err = cli(capfd, "role", "remove", "hub")
    assert code == EXIT_USAGE and "role 'hub' is used by: desk" in err
    assert cli(capfd, "role", "remove", "spare")[1].strip() == "role 'spare' removed from profile default"
    assert profiles.defined_roles("default") == {"hub": "the hub"}


def test_a_board_with_several_ports_is_one_board_with_a_line_for_each_port(capfd, ports, types_file, monkeypatch):
    types_file.write_text(TYPES + '[[types]]\nname = "nrf"\nvid = "1366"\npid = "1065"\nid = "usb-serial"\n')
    monkeypatch.setattr(familiar_ports, "holders", lambda device: (
        [familiar_ports.Holder(7, "picocom", False)] if device == "/dev/ttyACM5" else []))
    ports += JLINK
    assert "added (nrf)" in cli(capfd, "board", "add", "nordic")[1]  # the only unknown board, not one of three
    assert cli(capfd, "board", "list")[1].splitlines() == [
        "/dev/ttyACM3 (3 ports): nordic (nrf)", "    port 00: /dev/ttyACM3", "    port 02: /dev/ttyACM4",
        "    port 04: /dev/ttyACM5, in use by picocom"]
    [row] = json.loads(cli(capfd, "--json", "board", "list")[1])
    assert (row["board"], row["port"], row["in_use"]) == ("nordic", "/dev/ttyACM3", ["picocom"])
    assert row["ports"][2] == {"port": "/dev/ttyACM5", "interface": "04", "name": None, "monitor": False,
                               "in_use": ["picocom"]}


NRF = '[[types]]\nname = "nrf"\nvid = "1366"\npid = "1065"\nid = "usb-serial"\n'


def test_a_port_is_chosen_for_the_monitor_and_named(capfd, ports, types_file, monkeypatch):
    types_file.write_text(TYPES + NRF)
    monkeypatch.setattr(familiar_ports, "holders", lambda device: [])
    ports += JLINK
    cli(capfd, "board", "add", "nordic")
    code, out, err = cli(capfd, "board", "port", "nordic", "4", "--monitor", "--name", "logs")
    assert code == EXIT_OK and out.strip() == "port 04 of board 'nordic': called logs, the monitor opens it"
    assert cli(capfd, "board", "port", "nordic", "00", "--name", "radio")[0] == EXIT_OK
    board = boards.load()["nordic"]  # read back from the file
    assert (board.monitor_port, board.port_names) == ("04", {"00": "radio", "04": "logs"})
    assert cli(capfd, "board", "list")[1].splitlines() == [
        "/dev/ttyACM5 (3 ports): nordic (nrf)", "    port 00: /dev/ttyACM3 (radio)", "    port 02: /dev/ttyACM4",
        "    port 04: /dev/ttyACM5 (logs, monitor)"]
    cli(capfd, "board", "rename", "nordic", "dk")
    assert boards.load()["dk"].monitor_port == "04"
    out = cli(capfd, "board", "port", "dk", "04", "--clear")[1]
    assert out.strip() == "port 04 of board 'dk': without a name, not the one of the monitor"
    assert (boards.load()["dk"].monitor_port, boards.load()["dk"].port_names) == ("", {"00": "radio"})


@pytest.mark.parametrize("args, error", [
    (("04",), "give --monitor, --name NAME or both, or --clear"),
    (("04", "--monitor", "--clear"), "give --monitor, --name NAME or both, or --clear"),
    (("logs", "--monitor"), "'logs' is not the number of a port"),
    (("a b/04", "--monitor"), "'a b/04' is not the number of a port"),
    (("04", "--name", "my logs"), "invalid port name 'my logs'"),
    (("04", "--name", "02"), "it looks like the number of a port"),
    (("04", "--name", "radio"), "another port of board 'nordic' is called 'radio' already"),
])
def test_a_port_that_cannot_be_set_changes_nothing(capfd, ports, types_file, args, error):
    before = {"nordic": boards.Board("nordic", "nrf", "1", port_names={"00": "radio"})}
    boards.save(before)
    code, out, err = cli(capfd, "board", "port", "nordic", *args)
    assert code == EXIT_USAGE and error in err
    assert boards.load() == before


def test_a_port_the_connected_board_does_not_have_is_warned_about(capfd, ports, types_file):
    boards.save({"nordic": boards.Board("nordic", "nrf", JLINK[0].serial)})
    ports += JLINK
    code, out, err = cli(capfd, "board", "port", "nordic", "05", "--monitor")
    assert code == EXIT_OK and "board 'nordic' has no port 05 now (its ports: 00, 02, 04)" in err


def test_the_port_of_the_type_is_used_until_the_board_has_its_own(types_file):
    types_file.write_text(TYPES + NRF + 'monitor_port = "04"\n')
    types, board = boards.all_types(), boards.Board("nordic", "nrf", JLINK[0].serial)
    assert boards.monitor_port(tuple(JLINK), board, types) == JLINK[2]
    assert boards.monitor_port(tuple(JLINK), None, types) == JLINK[2]  # an unknown board: by the only type that fits
    assert boards.monitor_port(tuple(JLINK), dataclasses.replace(board, monitor_port="02"), types) == JLINK[1]
    assert boards.monitor_port(tuple(JLINK[:1]), board, types) is None  # not there now: never another one
    assert boards.monitor_port((ESP,), None, types) == ESP


@pytest.mark.parametrize("line, error", [
    ('monitor_port = "4"', "monitor_port is the number of a port"),
    ('monitor_port = 4', "monitor_port is the number of a port"),
    ('port_names = { "04" = "a b" }', "port_names are the names of its ports"),
    ('port_names = { "02" = "a", "04" = "a" }', "port_names are the names of its ports"),
    ('links = "usb"', "links must be a list of entries"),
    ('links = [{ name = "usb", vid = "303a" }]', "links: vid and pid are required"),
    ('links = [{ vid = "303a", pid = "1001" }]', "links: name is required"),
    ('links = [{ name = "a", vid = "303a", pid = "1001" }, { name = "b", vid = "303A", pid = "1001" }]',
     "the device of 'b' is linked twice"),
])
def test_wrong_ports_in_the_file_of_the_boards_are_refused(line, error):
    boards.boards_path().parent.mkdir(parents=True, exist_ok=True)
    boards.boards_path().write_text(HEAD + f'[[boards]]\nname = "a"\ntype = "t"\nid = "1"\n{line}\n')
    with pytest.raises(ConfigError, match=error):
        boards.load()


STM = '[[types]]\nname = "stm"\nvid = "0483"\npid = "3748"\nid = "usb-serial"\nserial_port = false\n'


def test_a_board_without_a_serial_port_is_found_when_its_type_says_so(capfd, ports, types_file, stlink):
    stlink()
    assert cli(capfd, "board", "list")[1].strip() == "no USB serial port connected"  # no type: it could be a mouse
    types_file.write_text(TYPES + STM)
    ports.append(ESP)
    assert cli(capfd, "board", "list")[1].splitlines()[1] == (
        "usb:3-6.4: unknown board (STMicroelectronics), type stm, id PROBE-1; "
        "add it: familiar board add NAME --port usb:3-6.4")
    assert cli(capfd, "board", "add", "disco", "--port", "usb:3-6.4")[0] == EXIT_OK
    assert cli(capfd, "board", "list")[1].splitlines()[1] == "usb:3-6.4: disco (stm, no serial port)"
    row = json.loads(cli(capfd, "--json", "board", "list")[1])[1]
    assert (row["board"], row["port"], row["ports"]) == ("disco", "usb:3-6.4", [])
    code, out, err = cli(capfd, "board", "monitor", "--board", "disco")
    assert code == EXIT_USAGE and "disco has no serial port" in err


def test_a_serial_number_of_other_characters_is_written_as_hex(ports, types_file, stlink):
    types_file.write_text(TYPES + STM)
    stlink(serial="H\x7f\x06\u00ffr")  # as Linux gives the bytes 48 7f 06 ff 72 of an old ST-LINK/V2
    [[port]] = boards.connected({"stm": boards.all_types()["stm"]}, {})
    assert port.serial == "487F06FF72" and not port.has_port


def test_a_board_without_a_serial_port_is_found_again_in_another_socket(ports, types_file, stlink):
    types_file.write_text(TYPES + STM)
    folder = stlink()
    [[port]] = boards.connected(boards.all_types(), {})
    folder.rename(folder.with_name("3-1"))
    assert boards.find_again(port).device == "usb:3-1"


def test_a_type_without_a_serial_port_has_no_port_for_the_monitor():
    assert "monitor_port is for a board with a serial port" in type_error(STM + 'monitor_port = "04"\n')


# The two sockets of one ESP32-S3 board: COM, always the same, and USB, which the program of the processor decides.
COM = boards.Port("/dev/ttyACM2", "1a86", "55d3", "COM-1", "wch.cn", "00", "3-1")
USB = boards.Port("/dev/ttyACM3", "303a", "1001", "AA:BB:CC:00:00:09", "Espressif", "00", "3-2")
USB_OTHER = boards.Port("/dev/ttyACM3", "303a", "4001", "123456", "Espressif", "00", "3-2")
S3 = boards.Board("s3", "s3", "COM-1")
S3_TYPE = '[[types]]\nname = "s3"\nvid = "1a86"\npid = "55d3"\nid = "usb-serial"\n'


@pytest.fixture
def s3(ports, types_file, monkeypatch):
    types_file.write_text(TYPES + S3_TYPE)
    monkeypatch.setattr(familiar_ports, "holders", lambda device: [])
    boards.save({"s3": S3})
    ports += [COM, USB]
    return ports


def test_a_linked_device_is_a_part_of_the_board(capfd, s3):
    assert len(cli(capfd, "board", "list")[1].splitlines()) == 2  # two boards, the second one unknown
    code, out, err = cli(capfd, "board", "link", "s3", "/dev/ttyACM3", "--name", "usb")
    assert code == EXIT_OK and out.strip() == ("'usb' is linked with board 's3' (port usb/00); the port for the "
                                               "monitor: familiar board port s3 PORT --monitor")
    assert cli(capfd, "board", "port", "s3", "usb/0", "--monitor", "--name", "logs")[0] == EXIT_OK
    assert cli(capfd, "board", "list")[1].splitlines() == [
        "/dev/ttyACM3 (2 ports): s3 (s3)", "    port 00: /dev/ttyACM2", "    port usb/00: /dev/ttyACM3 (logs, monitor)"]
    out = cli(capfd, "--json", "board", "list")[1]
    [row] = json.loads(out)
    assert row["links"] == [{"name": "usb", "connected": True}] and row["main_connected"] and USB.serial not in out
    assert cli(capfd, "board", "rename", "s3", "dk")[0] == EXIT_OK
    assert boards.load()["dk"].links == (boards.Link("usb", "303a", "1001", USB.serial),)
    assert cli(capfd, "board", "unlink", "dk", "usb")[0] == EXIT_OK
    assert boards.load()["dk"] == dataclasses.replace(S3, name="dk")  # what was set for its port goes too
    assert USB.serial not in log.path_of("default").read_text()


def test_a_link_knows_every_way_the_device_presents_itself(capfd, s3):
    cli(capfd, "board", "link", "s3", "/dev/ttyACM3", "--name", "usb")
    s3[:] = [COM, USB_OTHER]
    assert "unknown board" in cli(capfd, "board", "list")[1]
    code, out, err = cli(capfd, "board", "link", "s3", "/dev/ttyACM3", "--name", "usb")
    assert code == EXIT_OK and "a common USB serial number" in err
    board = boards.load()["s3"]
    for usb in (USB, USB_OTHER):
        s3[:] = [COM, usb]
        [[com, linked]] = boards.connected({}, {"s3": board})
        assert com == COM and linked.number == "usb/00"
    s3[:] = [COM, dataclasses.replace(USB, device="/dev/ttyACM7")]  # another program, another port: the same socket
    assert boards.find_again(linked, board).device == "/dev/ttyACM7"


def test_two_devices_that_fit_one_link_are_taken_for_neither(s3):
    board = dataclasses.replace(S3, links=(boards.Link("uart", "1a86", "7523"),))
    other = dataclasses.replace(CH, device="/dev/ttyUSB1")
    s3[:] = [COM, CH]
    assert [len(found) for found in boards.connected({}, {"s3": board})] == [2]
    s3.append(other)
    assert boards.connected({}, {"s3": board}) == [(COM,), (CH,), (other,)]


def test_a_board_with_only_a_linked_device_connected(capfd, s3):
    boards.save({"s3": dataclasses.replace(S3, links=(boards.Link("usb", "303a", "1001", USB.serial),))})
    s3[:] = [USB]
    assert cli(capfd, "board", "list")[1].splitlines() == [
        "/dev/ttyACM3 (1 of 2 devices): s3 (s3)", "    port usb/00: /dev/ttyACM3 (monitor)"]
    assert "linked with board 's3': unlink it first" in cli(capfd, "board", "add", "x", "--port", "/dev/ttyACM3")[2]
    s3[:] = [COM]
    assert cli(capfd, "board", "list")[1].splitlines()[0] == "/dev/ttyACM2 (1 of 2 devices): s3 (s3)"


def test_an_adapter_is_the_serial_port_of_a_board_without_one(capfd, ports, types_file, stlink):
    types_file.write_text(TYPES + STM)
    stlink()
    boards.save({"disco": boards.Board("disco", "stm", "PROBE-1")})
    ports.append(CH)
    code, out, err = cli(capfd, "board", "link", "disco", "/dev/ttyUSB0", "--name", "uart")
    assert code == EXIT_OK and "has no USB serial number" in err and "the monitor opens port uart/00" in out
    assert cli(capfd, "board", "list")[1].splitlines() == [
        "/dev/ttyUSB0: disco (stm)", "    port uart/00: /dev/ttyUSB0 (monitor)"]
    ports.clear()
    err = cli(capfd, "board", "monitor", "--board", "disco")[2]
    assert "disco has no serial port now (linked with it: uart)" in err


@pytest.mark.parametrize("args, error", [
    (("s3", "/dev/ttyACM2", "--name", "usb"), "is a port of board 's3' of the collection"),
    (("s3", "/dev/ttyACM3", "--name", "a b"), "invalid link name 'a b'"),
    (("gone", "/dev/ttyACM3", "--name", "usb"), "no board 'gone'"),
    (("s3", "/dev/ttyACM9", "--name", "usb"), "no USB serial port /dev/ttyACM9"),
    (("s3", "/dev/ttyACM0", "--name", "usb"), "/dev/ttyACM0 is linked with board 'desk' already, as 'cable'"),
    (("desk", "/dev/ttyACM3", "--name", "cable"), "'cable' of board 'desk' is connected now, on /dev/ttyACM0"),
])
def test_what_cannot_be_linked_changes_nothing(capfd, s3, args, error):
    before = {"s3": S3, "desk": boards.Board("desk", "esp32c6-usb", "X", links=(
        boards.Link("cable", "303a", "1001", ESP_ID),))}
    boards.save(before)
    s3.append(ESP)
    code, out, err = cli(capfd, "board", "link", *args)
    assert code == EXIT_USAGE and error in err
    assert boards.load() == before


def test_list_all_shows_boards_not_connected(capfd, ports, types_file):
    cli(capfd, "board", "add", "old", "--id", "x1", "--type", "ch340")
    rows = json.loads(cli(capfd, "--json", "board", "list", "--all")[1])
    assert [(r["board"], r["port"]) for r in rows] == [("old", None)]


def test_identify_warns_and_needs_a_yes(capfd, ports, types_file):
    ports.append(CH)
    code, out, err = cli(capfd, "board", "identify", "/dev/ttyUSB0")
    assert code == EXIT_USAGE and "The board resets" in err and "add --yes" in err
    assert "MAC on" not in out
    code, out, err = cli(capfd, "board", "identify", "/dev/ttyUSB0", "--yes")
    assert code == EXIT_OK and out == "MAC on /dev/ttyUSB0\n"
    text = log.path_of("default").read_text()
    assert "user action: read the identifier of the unknown board on /dev/ttyUSB0 (QinHeng) (ch340)" in text


def test_identify_needs_a_read_id_and_a_connected_port(capfd, ports, types_file):
    ports.append(ESP)
    assert "type 'esp32c6-usb' has no read_id" in cli(capfd, "board", "identify", "/dev/ttyACM0", "--yes")[2]
    assert "no USB serial port /dev/ttyUSB9" in cli(capfd, "board", "identify", "/dev/ttyUSB9")[2]


def test_failed_identify(capfd, ports):
    path = boards.types_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TYPES.replace('read_id = ["echo", "MAC on {port}"]', 'read_id = ["false"]'))
    ports.append(CH)
    assert cli(capfd, "board", "identify", "/dev/ttyUSB0", "--yes")[0] == EXIT_FAILED


def test_types_list(capfd, types_file):
    code, out, err = cli(capfd, "board", "types")
    assert "esp32c6-usb  303a:1001  id: usb-serial  (user)  ESP32-C6, built-in USB" in out
    assert "    read the id: esptool.py --port {port} read_mac" in out


def test_invalid_types_file_is_a_config_error(capfd):
    boards.types_path().parent.mkdir(parents=True, exist_ok=True)
    boards.types_path().write_text(HEAD + '[[types]]\nname = "x"\n')
    assert cli(capfd, "board", "types")[0] == EXIT_CONFIG
