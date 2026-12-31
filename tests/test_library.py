# SPDX-License-Identifier: Apache-2.0
"""The library: the boards of the collection and the modules of every project the profiles know."""

import json

import pytest

from familiar.boards import inventory
from familiar.cli.main import main
from familiar.common.errors import EXIT_OK, EXIT_USAGE
from familiar.config import profiles

HEAD = '[familiar]\nformat = "v1"\n'

LAB = HEAD + """
[project]
name = "Imp Lab"

[[devices]]
name = "headless"
help = "the hub without a screen"
board = "XIAO ESP32-C6"
parts = ["AHT10 sensor", "SD card reader"]
docs = "doc/missing.md"
wiring = "headless.txt"
"""

GARDEN = HEAD + """
[[devices]]
name = "soil"
parts = ["aht10 sensor"]
"""


@pytest.fixture
def library(home):
    """The project of the working folder (Imp Lab), another one in the profile garden, two boards."""
    (home / "work" / "familiar.toml").write_text(LAB)
    garden = home / "garden"
    garden.mkdir()
    (garden / "familiar.toml").write_text(GARDEN)
    profiles.ensure_default()
    profiles.create("garden", garden)
    inventory.save({"xiao-1": inventory.Board("xiao-1", "xiao-esp32c6", "SECRET-ID-1", "the one with the red wire"),
                    "spare": inventory.Board("spare", "xiao-esp32c6", "SECRET-ID-2")})
    with profiles.path_of("garden").open("a") as f:
        f.write('\n[roles]\nxiao-1 = "node"\n\n[extra_roles]\nxiao-1 = ["hub"]\n')
    return home


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def test_the_library_joins_the_projects_of_every_profile(library, capfd):
    code, out, _ = cli(capfd, "--json", "library")
    data = json.loads(out)
    assert code == EXIT_OK and data["problems"] == []
    assert [b["name"] for b in data["boards"]] == ["spare", "xiao-1"]
    assert data["boards"][0]["roles"] == []
    assert data["boards"][1]["roles"] == [
        {"profile": "garden", "project": "garden", "role": "node", "extra_roles": ["hub"]}]
    used = {m["name"].casefold(): [(p["project"], [d["name"] for d in p["devices"]]) for p in m["projects"]]
            for m in data["modules"]}
    assert used == {"aht10 sensor": [("garden", ["soil"]), ("Imp Lab", ["headless"])],
                    "sd card reader": [("Imp Lab", ["headless"])]}


def test_the_text_never_shows_the_identifier_of_a_board(library, capfd):
    for argv in (["library"], ["library", "xiao-1"], ["--json", "library"]):
        code, out, err = cli(capfd, *argv)
        assert code == EXIT_OK and "SECRET-ID" not in out + err
    assert "garden (node, +hub)" in cli(capfd, "library")[1]


def test_one_board_and_one_module(library, capfd):
    _, out, _ = cli(capfd, "library", "xiao-1")
    assert "the one with the red wire" in out and "profile garden" in out
    _, out, _ = cli(capfd, "library", "AHT10 SENSOR")  # any case, as the names are joined
    assert "soil" in out and "headless.txt" in out and "doc/missing.md: no such file" in out
    code, _, err = cli(capfd, "library", "nothing")
    assert code == EXIT_USAGE and "no board or module 'nothing'" in err


def test_the_same_file_in_two_profiles_is_one_project(library, capfd):
    profiles.create("garden2", library / "garden")
    data = json.loads(cli(capfd, "--json", "library", "aht10 sensor")[1])
    assert data["kind"] == "module"
    assert [p["project"] for p in data["projects"]] == ["garden", "Imp Lab"]


def test_a_damaged_project_is_a_warning_and_the_rest_is_shown(library, capfd):
    (library / "garden" / "familiar.toml").write_text("not toml [")
    profiles.create("gone", library / "garden")
    (library / "config" / "familiar" / "profiles" / "gone.toml").write_text(
        HEAD + '[profile]\nproject = "/no/such/folder"\n')
    code, out, _ = cli(capfd, "library")
    assert code == EXIT_OK
    assert "warning: profile garden: " in out and "warning: profile gone: " in out
    assert "SD card reader" in out
    assert "profile garden (node, +hub)" in out  # the role is in the profile, which is fine


def test_an_empty_library(home, capfd):
    code, out, _ = cli(capfd, "library")
    assert code == EXIT_OK and "none (familiar board add)" in out
