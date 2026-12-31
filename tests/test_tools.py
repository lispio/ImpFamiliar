# SPDX-License-Identifier: Apache-2.0
"""The tools of a board and of a command, and the programmer of a variant: read, checked, written, and warned about
before a run. Nothing is hidden: a command that does not fit a board still runs, after the warning."""

import json

import pytest

from familiar.boards import inventory, ports, usb
from familiar.cli.main import main
from familiar.common import log
from familiar.common.errors import EXIT_OK, EXIT_USAGE, ConfigError
from familiar.config import profiles
from familiar.project import fill, loading
from familiar.project.model import CommandDef, Variant

from data import ESP, ESP_ID

LAB = """\
[familiar]
format = "v1"

[[types]]
name = "esp"
vid = "303a"
pid = "1001"
id = "usb-serial"

[[variants.app]]
name = "nrf"
programmer = "jlink"

[[variants.app]]
name = "stm"
programmer = ["stlink"]

[[variants.app]]
name = "any"

[[commands]]
name = "flash"
variant = "app"
board = true
tools = ["west", "jlink"]
run = ["echo", "flash {app.name} to {port}"]

[[commands]]
name = "plain"
run = ["echo", "plain"]
"""


@pytest.fixture
def lab(home, monkeypatch):
    """The project; desk (nexus) in the collection, without tools. The list is what is connected, nothing at first."""
    (home / "work" / "familiar.toml").write_text(LAB)
    profiles.ensure_default()
    inventory.save({"desk": inventory.Board("desk", "esp", ESP_ID, "a note")})
    profiles.set_role("default", "desk", "nexus")
    connected = []
    monkeypatch.setattr(usb, "scan", lambda: list(connected))
    monkeypatch.setattr(ports, "holders", lambda device: [])
    return connected


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


# --- read and checked -------------------------------------------------------------------------------------------

def test_the_tools_of_a_command_and_the_programmer_of_a_variant_are_read(lab, home):
    proj = loading.load(home / "work" / "familiar.toml")
    assert proj.commands["flash"].tools == ("west", "jlink") and proj.commands["plain"].tools == ()
    variants = proj.variants["app"]
    assert [variants[n].programmer for n in ("nrf", "stm", "any")] == [("jlink",), ("stlink",), ()]
    assert "programmer" not in variants["nrf"].values  # for familiar, not a value of the steps


@pytest.mark.parametrize("old, new, message", [
    ('tools = ["west", "jlink"]', 'tools = "west"', "tools is a list of names of tools"),
    ('tools = ["west", "jlink"]', 'tools = ["west", "west"]', "tools is a list of names of tools, each once"),
    ('tools = ["west", "jlink"]', 'tools = ["a b"]', "tools is a list of names of tools"),
    ('name = "plain"\n', 'name = "plain"\ntools = ["west"]\n', "tools is for a command with board = true"),
    ('programmer = "jlink"', "programmer = 3", "programmer is a name or a list of names of tools"),
    ('{app.name} to', '{app.programmer} to', "{app.programmer}: programmer of a variant is for familiar"),
])
def test_wrong_tools_are_refused_with_the_entry(lab, home, old, new, message):
    path = home / "work" / "familiar.toml"
    assert old in LAB
    path.write_text(LAB.replace(old, new, 1))
    with pytest.raises(ConfigError) as e:
        loading.load(path)
    assert message in str(e.value)


def test_wrong_tools_of_a_board_are_refused(lab):
    path = inventory.boards_path()
    path.write_text(path.read_text().replace('note = "a note"', 'note = "a note"\ntools = "jlink"'))
    with pytest.raises(ConfigError, match="board 'desk': tools is a list of names of tools"):
        inventory.load()


# --- what fits ----------------------------------------------------------------------------------------------------

def _command(tools=("west", "jlink"), board=True):
    return CommandDef("flash", "", None, (("true",),), False, False, False, board=board, tools=tools)


@pytest.mark.parametrize("command, board_tools, fits", [
    (_command(), ("jlink",), False),  # the board has not all of them
    (_command(), ("esp", "jlink", "west"), True),
    (_command(), (), True),  # a board that says none
    (_command(tools=()), ("jlink",), True),  # a command that says none
    (_command(board=False), ("jlink",), True),  # a command that works on no board
])
def test_a_board_fits_a_command_with_all_its_tools(command, board_tools, fits):
    assert fill.fits_board(command, board_tools) is fits


@pytest.mark.parametrize("command, programmer, fits", [
    (_command(), ("jlink",), True),
    (_command(), ("stlink", "west"), True),  # one of them is enough
    (_command(), ("stlink",), False),
    (_command(), (), True),  # a variant that says none
    (_command(tools=()), ("stlink",), True),
])
def test_a_variant_fits_a_command_with_one_of_its_tools(command, programmer, fits):
    assert fill.fits_variant(command, Variant("v", "", {"name": "v"}, programmer)) is fits
    assert fill.fits_variant(command, None)  # a command without variants


# --- the tools of a board -----------------------------------------------------------------------------------------

def test_the_tools_of_a_board_are_written_shown_and_cleared(capfd, lab):
    code, out, err = cli(capfd, "board", "tools", "desk", "jlink", "esp", "jlink")
    assert code == EXIT_OK and out == "board 'desk': tools jlink, esp\n"
    assert "warning: no command of this project needs esp" in err  # written all the same
    board = inventory.load()["desk"]
    assert (board.tools, board.type, board.id, board.note) == (("jlink", "esp"), "esp", ESP_ID, "a note")
    assert json.loads(cli(capfd, "--json", "board", "list", "--all")[1])[0]["tools"] == ["jlink", "esp"]
    assert "not connected: desk (esp, role nexus, tools jlink, esp)" in cli(capfd, "board", "list", "--all")[1]
    code, out, err = cli(capfd, "board", "tools", "desk", "--clear")
    assert code == EXIT_OK and out == "board 'desk': no tools: any command fits it\n"
    assert inventory.load()["desk"].tools == () and "tools" not in inventory.boards_path().read_text().split("[[")[-1]
    assert "not connected: desk (esp, role nexus)" in cli(capfd, "board", "list", "--all")[1]
    text = log.path_of("default").read_text()
    assert "board tools changed: desk" in text and "board tools cleared: desk" in text


@pytest.mark.parametrize("argv, message", [
    (("desk",), "give the tools, or --clear"),
    (("desk", "jlink", "--clear"), "give the tools, or --clear"),
    (("desk", "a b"), "invalid tool name 'a b'"),
    (("nope", "jlink"), "no board 'nope' in the collection"),
])
def test_board_tools_needs_tools_or_clear(capfd, lab, argv, message):
    code, out, err = cli(capfd, "board", "tools", *argv)
    assert code == EXIT_USAGE and message in err
    assert inventory.load()["desk"].tools == ()


def test_a_board_is_added_with_its_tools(capfd, lab):
    code, out, err = cli(capfd, "--json", "board", "add", "bench", "--id", "X-1", "--type", "esp",
                         "--tools", "west", "--tools", "jlink")
    assert code == EXIT_OK and json.loads(out)["tools"] == ["west", "jlink"] and "warning" not in err
    assert inventory.load()["bench"].tools == ("west", "jlink")


# --- warned about, never hidden -----------------------------------------------------------------------------------

def test_a_board_without_the_tools_and_a_variant_of_another_programmer_are_warnings(capfd, lab):
    lab.append(ESP)
    cli(capfd, "board", "tools", "desk", "jlink")
    code, out, err = cli(capfd, "run", "flash", "stm", "--yes")
    assert code == EXIT_OK and out == "flash stm to /dev/ttyACM0\n"  # it runs, after the warnings
    assert "familiar: desk (role nexus): This board uses jlink; flash needs west, jlink." in err
    assert "familiar: desk (role nexus): The variant stm is flashed with stlink; flash uses west, jlink." in err


def test_a_board_with_the_tools_and_a_fitting_variant_are_not_warned_about(capfd, lab):
    lab.append(ESP)
    cli(capfd, "board", "tools", "desk", "west", "jlink", "esptool")
    code, out, err = cli(capfd, "run", "flash", "nrf", "--yes")
    assert code == EXIT_OK and "This board uses" not in err and "is flashed with" not in err


def test_why_a_command_does_not_fit_is_said_in_a_few_words(open_ctx, lab):
    from familiar import actions
    ctx = open_ctx()
    unfit = actions.act_run.unfit
    assert unfit(ctx, "flash", "desk", ("jlink",)) == "needs west, jlink; desk uses jlink"
    assert unfit(ctx, "flash", "desk", ("jlink",), "stm") == ("needs west, jlink; desk uses jlink; "
                                                              "stlink: not with west, jlink")
    assert unfit(ctx, "flash", "desk", ("west", "jlink"), "nrf") == ""
    assert unfit(ctx, "flash", None, (), "stm") == "stlink: not with west, jlink"  # no board: only the build
    assert unfit(ctx, "flash", "desk", (), "gone") == ""  # a variant that is not there any more
    assert unfit(ctx, "plain", "desk", ("jlink",)) == ""  # it works on no board


def test_the_list_says_the_tools_and_which_variants_fit(capfd, lab):
    rows = {r["name"]: r for r in json.loads(cli(capfd, "--json", "run", "--list")[1])}
    assert rows["flash"]["tools"] == ["west", "jlink"] and rows["plain"]["tools"] == []
    rows = json.loads(cli(capfd, "--json", "run", "flash", "--list")[1])
    assert [(r["name"], r["programmer"], r["fits"]) for r in rows] == [
        ("nrf", ["jlink"], True), ("stm", ["stlink"], False), ("any", [], True)]
    lines = [line.rstrip() for line in cli(capfd, "run", "flash", "--list")[1].splitlines()]
    assert lines == ["nrf", "stm  (stlink: not with west, jlink)", "any"]
