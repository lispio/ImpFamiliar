# SPDX-License-Identifier: Apache-2.0
"""familiar config init: a new project configuration."""

import json
import os
import re

import pytest

from familiar.project import loading
from familiar.cli.main import main
from familiar.common import log
from familiar.common.errors import EXIT_CONFIG, EXIT_OK, EXIT_USAGE
from familiar.config import profiles, starter


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def test_a_new_file_works_at_once(capfd, home):
    code, out, err = cli(capfd, "config", "init")
    path = home / "work" / "familiar.toml"
    assert code == EXIT_OK and out.splitlines()[:2] == [f"created: {path}", "it has one command: familiar run hello"]
    proj = loading.load(path)
    assert list(proj.commands) == ["hello"] and proj.card.name == "work"
    code, out, err = cli(capfd, "run", "hello", "--yes")  # nothing is trusted by itself: --yes, or the question
    assert code == EXIT_OK and "Hello from familiar" in out


def test_the_new_file_is_not_trusted_by_itself(capfd, home):
    cli(capfd, "config", "init")
    assert json.loads(cli(capfd, "--json", "config", "check")[1])["project_trusted"] is False


def test_the_examples_are_valid_without_their_comment_sign(home):
    path = home / "work" / "familiar.toml"
    text = re.sub(r"^#(?=\S)", "", starter.text("lab"), flags=re.MULTILINE)
    path.write_text(text)
    # the file of the pipelines is shown whole, in a comment
    shown = re.findall(r"^#     (.*)$", starter.text("lab"), flags=re.MULTILINE)
    (home / "work" / "pipelines.toml").write_text("\n".join(shown))
    proj = loading.load(path)
    assert list(proj.commands) == ["hello", "build", "flash"] and list(proj.roles) == ["node"]
    assert proj.pipelines.project == "lab" and len(proj.pipelines.by_name["check"].steps) == 3
    assert list(proj.types) == ["esp32c6-usb"] and list(proj.card.devices) == ["sensor-node"]
    assert set(proj.paths) == {"builds", "scripts", "wiring"} and proj.card.notes == "doc/notes.txt"


def test_a_file_that_is_there_is_never_changed(capfd, home):
    path = home / "work" / "familiar.toml"
    path.write_text('[familiar]\nformat = "v1"\n')
    code, out, err = cli(capfd, "config", "init")
    assert code == EXIT_USAGE and "is there already: nothing was changed" in err
    assert path.read_text() == '[familiar]\nformat = "v1"\n'
    other = home / "other"
    other.mkdir()
    os.symlink(home / "elsewhere.toml", other / "familiar.toml")  # a link to nothing: not followed
    assert cli(capfd, "config", "init", str(other))[0] == EXIT_USAGE and not (home / "elsewhere.toml").exists()


def test_the_folder_may_be_given_and_must_be_there(capfd, home):
    (home / "work" / "new lab").mkdir()
    assert cli(capfd, "config", "init", "new lab")[0] == EXIT_OK
    assert loading.load(home / "work" / "new lab" / "familiar.toml").card.name == "new lab"
    code, out, err = cli(capfd, "config", "init", "nowhere")
    assert code == EXIT_USAGE and "no such folder" in err and not (home / "work" / "nowhere").exists()


def test_a_profile_with_its_own_configuration_is_told_about(capfd, home):
    other = home / "other.toml"
    other.write_text('[familiar]\nformat = "v1"\n')
    profiles.create("lab", config_file=str(other))
    code, out, err = cli(capfd, "--profile", "lab", "config", "init")
    assert code == EXIT_OK and f"warning: profile lab uses {other} in every folder, not the new file" in out
    assert f"familiar profile create NAME --project {home / 'work'} --project-config" in out


def test_a_file_of_a_folder_above_is_told_about(capfd, home):
    cli(capfd, "config", "init")
    (home / "work" / "inner").mkdir()
    out = cli(capfd, "config", "init", "inner")[1]
    assert f"in this folder it is used instead of {home / 'work' / 'familiar.toml'}" in out


@pytest.mark.parametrize("name", ["", "a\nb", 'q"uote\\', "żółw 🐢"])
def test_any_name_of_a_folder_gives_a_valid_file(home, name):
    path = home / "work" / "familiar.toml"
    path.write_text(starter.text(name), encoding="utf-8")
    assert loading.load(path).card.name == (name if name.isprintable() and name else "my project")


def test_without_a_configuration_the_error_names_config_init(capfd):
    code, out, err = cli(capfd, "run")
    assert code == EXIT_CONFIG and "familiar config init" in err


def test_the_log_has_no_path(capfd, home):
    cli(capfd, "config", "init")
    text = log.path_of("default").read_text()
    assert "config init: a new project configuration" in text and str(home) not in text
