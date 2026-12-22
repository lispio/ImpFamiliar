# SPDX-License-Identifier: Apache-2.0
"""The card of a project: familiar project, its devices, parts, documents and notes."""

import json
import os
from pathlib import Path

import pytest

from familiar import project
from familiar.project import card
from familiar.cli import main
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE, ConfigError

HEAD = '[familiar]\nformat = "v1"\n'

LAB = HEAD + """
[project]
name = "Imp Lab"
help = "sensor nodes and their hub"
notes = "doc/notes.txt"

[[docs]]
name = "Hardware"
link = "doc/hardware.md#nodes"

[[docs]]
name = "Source"
link = "https://example.org/lab"

[[devices]]
name = "headless"
help = "the hub without a screen"
group = "hub"
board = "XIAO ESP32-C6"
parts = ["AHT10 sensor", "SD card reader"]
docs = "doc/hardware.md"
wiring = "doc/headless.txt"

[[devices]]
name = "th1"
group = "nodes"
parts = ["aht10 sensor"]
"""


@pytest.fixture
def lab(home):
    folder = home / "work"
    (folder / "familiar.toml").write_text(LAB)
    (folder / "doc").mkdir()
    (folder / "doc" / "hardware.md").write_text("# Hardware\n")
    (folder / "doc" / "notes.txt").write_text("FLASHING\n  hold BOOT\n")
    (folder / "doc" / "headless.txt").write_text("XIAO D4 ---- SDA  AHT10\n     D5 ---- SCL\n")
    return folder


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def error_of(home, text):
    path = home / "work" / "familiar.toml"
    path.write_text(HEAD + text)
    with pytest.raises(ConfigError) as e:
        project.load(path)
    return str(e.value)


def test_the_card_shows_the_devices_in_groups_and_where_each_part_is(capfd, lab):
    code, out, err = cli(capfd, "project")
    assert code == EXIT_OK and out.startswith("Imp Lab: sensor nodes and their hub\n") and "warning" not in out
    assert "devices: hub\n  headless  the hub without a screen\n\ndevices: nodes\n  th1\n" in out
    assert "parts:\n  AHT10 sensor    headless, th1\n  SD card reader  headless\n" in out
    assert "  Source    https://example.org/lab\n" in out
    data = json.loads(cli(capfd, "--json", "project")[1])
    assert data["parts"][0] == {"name": "AHT10 sensor", "devices": ["headless", "th1"]}
    assert data["trusted"] is False and data["problems"] == []


def test_a_project_that_says_nothing_of_itself_has_a_card_too(capfd, home):
    (home / "work" / "familiar.toml").write_text(HEAD)
    code, out, err = cli(capfd, "project")
    assert code == EXIT_OK and out.startswith("work\n")  # the name of its folder
    assert not any(word in out for word in ("devices", "parts:", "docs:", "notes:"))


def test_without_a_project_there_is_no_card(capfd):
    code, out, err = cli(capfd, "project")
    assert code == EXIT_CONFIG and "no project configuration" in err


def test_one_device_with_its_wiring_as_drawn(capfd, lab):
    code, out, err = cli(capfd, "project", "headless")
    assert code == EXIT_OK and "board   XIAO ESP32-C6\n" in out
    assert out.endswith("wiring (doc/headless.txt):\n\nXIAO D4 ---- SDA  AHT10\n     D5 ---- SCL\n")
    code, out, err = cli(capfd, "project", "nexus")
    assert code == EXIT_USAGE and "no device 'nexus' (devices: headless, th1)" in err


def test_the_notes_are_shown_as_written_and_only_their_first_100_lines(capfd, lab):
    assert cli(capfd, "project", "--notes")[1] == "FLASHING\n  hold BOOT\n"
    (lab / "doc" / "notes.txt").write_text("".join(f"line {i}\n" for i in range(1, 102)))
    shown = cli(capfd, "project", "--notes")[1].splitlines()
    assert shown[99] == "line 100"
    assert shown[100:] == ["... only the first 100 lines are shown; the rest: doc/notes.txt"]
    assert cli(capfd, "project", "th1", "--notes")[0] == EXIT_USAGE


def test_a_project_without_notes_says_how_to_add_them(capfd, home):
    (home / "work" / "familiar.toml").write_text(HEAD)
    code, out, err = cli(capfd, "project", "--notes")
    assert code == EXIT_USAGE and "the project has no notes" in err


def test_a_file_that_is_not_there_is_a_warning_on_the_card_and_of_the_doctor(capfd, lab):
    for name in ("notes.txt", "headless.txt", "hardware.md"):
        (lab / "doc" / name).unlink()
    code, out, err = cli(capfd, "project")
    assert code == EXIT_OK and f"warning: doc/notes.txt: no such file in {lab}" in out
    assert out.count("warning: doc/hardware.md: no such file") == 1  # named twice on the card, told once
    assert "warning: doc/headless.txt: no such file" in out
    assert "warning: doc/headless.txt: no such file" in cli(capfd, "project", "headless")[1]
    assert cli(capfd, "project", "--notes")[0] == EXIT_FAILED
    rows = json.loads(cli(capfd, "--json", "doctor")[1])
    assert ("warning", f"project card: doc/notes.txt: no such file in {lab}") in [
        (r["status"], r["message"]) for r in rows if r["check"] == "card"]


def test_a_text_file_cannot_steer_the_terminal(capfd, lab):
    (lab / "doc" / "notes.txt").write_bytes(b"\x1b]0;title\x07\x1b[2Jred\tx\r\n\xff\n")
    out = cli(capfd, "project", "--notes")[1]
    assert "\x1b" not in out and "\x07" not in out and "red" in out


def test_a_link_out_of_the_project_is_not_followed(capfd, lab, home):
    (home / "secret.txt").write_text("secret")
    (lab / "doc" / "notes.txt").unlink()
    os.symlink(home / "secret.txt", lab / "doc" / "notes.txt")
    code, out, err = cli(capfd, "project", "--notes")
    assert code == EXIT_FAILED and "secret" not in out + err and "outside its folder" in err


IN_FOLDER = HEAD + """
[paths]
wiring = "{project}/doc/wiring"

[[devices]]
name = "th1"
wiring = "th1.txt"
"""


def test_the_drawings_have_a_folder_of_their_own_and_the_profile_may_move_it(capfd, home):
    work, mine = home / "work", home / "mine"
    (work / "familiar.toml").write_text(IN_FOLDER)
    (work / "doc" / "wiring").mkdir(parents=True)
    (work / "doc" / "wiring" / "th1.txt").write_text("of the project\n")
    mine.mkdir()  # outside the project: the user may
    (mine / "th1.txt").write_text("mine\n")
    assert cli(capfd, "project", "th1")[1].endswith("wiring (th1.txt):\n\nof the project\n")
    assert cli(capfd, "--path", f"wiring={mine}", "project", "th1")[1].endswith("\n\nmine\n")
    assert cli(capfd, "profile", "path", "wiring", str(mine))[0] == EXIT_OK
    assert cli(capfd, "project", "th1")[1].endswith("\n\nmine\n")


def test_without_the_folder_of_the_drawings_one_warning(capfd, home):
    second = '[[devices]]\nname = "th2"\nwiring = "th2.txt"\n'
    (home / "work" / "familiar.toml").write_text(IN_FOLDER + second)
    out = cli(capfd, "project")[1]
    assert out.count("warning: ") == 1 and "is not a folder" in out
    rows = json.loads(cli(capfd, "--json", "doctor")[1])
    told = [r["message"] for r in rows if "wiring" in r["message"]]
    assert len(told) == 1 and told[0].endswith("the drawings of the devices are not shown")


def test_the_project_may_not_put_the_drawings_outside_its_folder(home):
    for folder in ("/etc", "{project}/..", "{project}/out"):
        if folder.endswith("out"):
            os.symlink(home, home / "work" / "out")  # a link that leads out of it
        assert "wiring must be in the folder of the project" in error_of(home, f'[paths]\nwiring = "{folder}"\n')


@pytest.mark.parametrize("text, message", [
    ('[project]\nnotes = "../notes.txt"\n', "notes must be a file in the folder of the project"),
    ('[project]\nnotes = "/etc/passwd"\n', "notes must be a file in the folder of the project"),
    ('[project]\nname = "a\\u001b[2J"\n', "name must be one line of text"),
    ('[[docs]]\nname = "x"\n', "docs entry 1: link must be one line of text"),
    ('[[docs]]\nname = "x"\nlink = "file:///etc/passwd"\n', "link must be a file of the project, or an address"),
    ('[[devices]]\nhelp = "x"\n', "devices entry 1: name is required"),
    ('[[devices]]\nname = "x"\n[[devices]]\nname = "x"\n', "device 'x': this name is used twice"),
    ('[[devices]]\nname = "x"\npins = "D1"\n', "device 'x': unknown key 'pins'"),
    ('[[devices]]\nname = "x"\nparts = "AHT10"\n', "parts is a list of texts"),
    ('[devices]\nname = "x"\n', "must be a list of entries: [[devices]]"),
])
def test_a_wrong_card_is_refused_with_the_reason(home, text, message):
    assert message in error_of(home, text)


def test_the_files_may_change_without_a_new_question_about_trust(capfd, lab):
    cli(capfd, "config", "trust", "--yes")
    (lab / "doc" / "notes.txt").write_text("new\n")
    assert json.loads(cli(capfd, "--json", "project")[1])["trusted"] is True


@pytest.mark.parametrize("folder, name", [("zephyr-samples", "Zephyr samples"), ("zephyr-boards", "Zephyr boards")])
def test_the_examples_are_valid_and_their_cards_complete(folder, name):
    path = Path(__file__).parent.parent / "examples" / folder / "familiar.toml"
    proj = project.load(path)  # its pipelines too
    assert proj.card.name == name and card.problems(proj) == []
