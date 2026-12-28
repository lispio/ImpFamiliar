# SPDX-License-Identifier: Apache-2.0
"""The archive: a command with archive_flash or archive_info keeps every build (familiar run), familiar archive info,
familiar config path archive."""

import hashlib
import json

import pytest

from familiar.archive import store
from familiar.cli.main import main
from familiar.common import log, paths
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK

LAB = """\
[familiar]
format = "v1"

[project]
name = "Imp Lab"

[[variants.app]]
name = "small"
role = "sensor"

[[variants.app]]
name = "big"

[[commands]]
name = "build"
variant = "app"
output = "{builds}/{app.name}"
run = ["sh", "-c", "mkdir -p \\"$0\\" && echo image > \\"$0/image.bin\\" && echo SSID=secret > \\"$0/.config\\" \
&& echo built", "{builds}/{app.name}"]
args = true
archive_flash = ["{builds}/{app.name}/image.bin"]
archive_info = ["{builds}/{app.name}/.config", "{builds}/{app.name}/runners.yaml"]

[[commands]]
name = "broken"
run = ["sh", "-c", "echo half > half.bin; exit 3"]
archive_flash = ["half.bin"]

[[commands]]
name = "plain"
run = ["true"]
"""


@pytest.fixture
def lab(home, capfd):
    path = home / "work" / "familiar.toml"
    path.write_text(LAB)
    assert cli(capfd, "config", "trust", "--yes")[0] == EXIT_OK
    return path


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def kept(role, variant):
    """The builds kept of a role and variant in current of Imp Lab, the oldest first."""
    where = store.builds_dir(store.default_folder(), "Imp Lab", role, variant)
    return [where / name for name in store.builds(where)]


def user_config(home, text):
    path = home / "config" / "familiar" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[familiar]\nformat = "v1"\n\n' + text)


def test_a_build_is_kept_with_its_files_its_log_and_what_it_was_made_with(capfd, lab, home):
    code, out, err = cli(capfd, "run", "build", "small", "--", "-v")
    assert code == EXIT_OK and "built" in out
    [build] = kept("sensor", "small")
    assert build.parent.parent.parent.parent.parent.name == "Imp-Lab"  # the name on the card, made a folder name
    assert f"build small: kept in the archive: {build}" in err
    record = json.loads((build / "build.json").read_text())
    image = (home / "work" / "build" / "small" / "image.bin").read_bytes()
    assert record["schema"] == 1 and record["id"] == build.name and record["result"] == "ok"
    assert record["exit_code"] == 0 and record["tag"] == "dev" and record["role"] == "sensor"
    assert (record["command"], record["variant"], record["project"]) == ("build", "small", "Imp Lab")
    assert record["variant_values"] == {"name": "small", "role": "sensor"}
    assert record["project_file_sha256"] == hashlib.sha256(lab.read_bytes()).hexdigest()
    assert record["steps"][-1][-1] == "-v"  # with the arguments after --
    assert record["flash"] == [{"name": "image.bin", "path": str(home / "work" / "build" / "small" / "image.bin"),
                                "size": len(image), "sha256": hashlib.sha256(image).hexdigest()}]
    assert [r["name"] for r in record["info"]] == [".config", "runners.yaml"]
    assert record["info"][1]["missing"] is True and not (build / "config" / "runners.yaml").exists()
    assert (build / "files" / "image.bin").read_bytes() == image
    assert (build / "config" / ".config").read_text() == "SSID=secret\n"
    assert record["size"] == len(image) + len("SSID=secret\n") + (build / "build.log").stat().st_size
    assert (build / "build.log").read_bytes().endswith(b" built\n")  # every line with its time, as --save
    for path in (build, build / "files", build / "config", build.parent.parent.parent.parent.parent):
        assert path.stat().st_mode & 0o777 == 0o700
    for path in (build / "build.json", build / "build.log", build / "files" / "image.bin"):
        assert path.stat().st_mode & 0o777 == 0o600
    text = log.path_of("default").read_text()
    assert "archive: build small kept, ok" in text
    assert str(home) not in text and "secret" not in text  # no path without --debug, never what is in the files


def test_a_variant_without_a_role_and_a_command_without_a_variant_have_folders_of_their_own(capfd, lab):
    assert cli(capfd, "run", "build", "big")[0] == EXIT_OK
    assert len(kept(None, "big")) == 1 and kept(None, "big")[0].parent.parent.name == store.NO_ROLE
    assert cli(capfd, "run", "broken")[0] == EXIT_FAILED
    [build] = kept(None, None)
    record = json.loads((build / "build.json").read_text())
    assert build.parent.name == store.NO_VARIANT
    assert (record["result"], record["exit_code"], record["variant"]) == ("failed", 3, None)  # every result is kept
    assert (build / "files" / "half.bin").read_text() == "half\n"


def test_a_command_without_the_archive_keeps_nothing(capfd, lab):
    assert cli(capfd, "run", "plain")[0] == EXIT_OK
    assert not store.default_folder().exists()


def test_with_save_the_output_goes_to_both_files(capfd, lab, home):
    saved = home / "out.log"
    assert cli(capfd, "run", "build", "big", "--save", str(saved))[0] == EXIT_OK
    [build] = kept(None, "big")
    assert saved.read_bytes().endswith(b" built\n")
    assert (build / "build.log").read_bytes() == saved.read_bytes()


def test_of_one_role_and_variant_only_the_newest_are_kept(capfd, lab, monkeypatch):
    monkeypatch.setattr(store, "LIMIT", 2)
    for _ in range(3):
        code, out, err = cli(capfd, "run", "build", "big")
        assert code == EXIT_OK
    first_gone = "the oldest builds of no-role/big taken away from current (more than 2): "
    assert first_gone in err
    builds = kept(None, "big")
    assert len(builds) == 2 and err.split(first_gone)[1].split()[0] not in [b.name for b in builds]
    assert "archive: 1 oldest build taken away" in log.path_of("default").read_text()


def test_a_folder_that_is_not_there_is_said_in_one_line_and_asked_about(capfd, lab, home):
    gone = home / "gone"
    user_config(home, f'[archive]\nfolder = "{gone}"\n')
    code, out, err = cli(capfd, "run", "build", "big")
    assert code != EXIT_OK and "built" not in out
    assert (f"familiar: the archive folder {gone} does not exist (set with familiar config path archive; --clear: "
            "the default)") in err
    assert "Run build big without keeping its build in the archive? needs your answer" in err  # no terminal: no
    code, out, err = cli(capfd, "run", "build", "big", "--yes")
    assert code == EXIT_OK and "built" in out and not gone.exists() and "kept in the archive" not in err
    text = log.path_of("default").read_text()
    assert "archive: the folder cannot be used" in text and str(gone) not in text


def test_a_file_in_place_of_the_folder_is_said(capfd, lab, home):
    file = home / "a-file"
    file.write_text("")
    user_config(home, f'[archive]\nfolder = "{file}"\n')
    assert f"the archive folder {file} is a file, not a folder" in cli(capfd, "run", "build", "big")[2]


def test_config_path_archive_sets_the_folder_and_clear_gives_the_default_again(capfd, lab, home):
    mine = (home / "mine").resolve()
    mine.mkdir()
    code, out, err = cli(capfd, "config", "path", "archive", str(mine))
    assert code == EXIT_OK and out.strip() == f"archive folder: {mine} (from user config), for every profile"
    assert cli(capfd, "run", "build", "big")[0] == EXIT_OK
    assert len(store.builds(store.builds_dir(mine, "Imp Lab", None, "big"))) == 1
    code, out, err = cli(capfd, "config", "path", "archive", "--clear")
    assert out.strip() == f"archive folder: {paths.data_dir() / 'archive'} (from default), for every profile"


def test_archive_info_says_what_is_kept_where_and_how_much_space_it_takes(capfd, lab):
    code, out, err = cli(capfd, "archive", "info")
    assert code == EXIT_OK
    top = store.default_folder()
    assert f"archive folder: {top} (from default), 0.0 MiB" in out  # not made yet: that is no problem
    assert f"current:        {top / 'Imp-Lab' / 'current'}, 0.0 MiB" in out
    assert "  the last 25 builds of each role and variant; the oldest go" in out
    assert "  files/  {builds}/{app.name}/image.bin" in out and "  config/ {builds}/{app.name}/.config" in out
    assert "command plain" not in out and "builds in current: 0" in out
    cli(capfd, "run", "build", "small")
    data = json.loads(cli(capfd, "--json", "archive", "info")[1])
    [build] = kept("sensor", "small")
    size = sum(p.stat().st_size for p in build.rglob("*") if p.is_file())
    assert data["problem"] is None and data["project"] == "Imp Lab" and data["size"] == size
    assert data["project_folder"] == str(top / "Imp-Lab") and data["project_size"] == size
    assert data["current"] == {"folder": str(top / "Imp-Lab" / "current"), "limit": store.LIMIT, "size": size,
                               "builds": [{"role": "sensor", "variant": "small", "builds": 1, "size": size}]}
    assert [c["name"] for c in data["commands"]] == ["build", "broken"]


def test_archive_list_shows_the_builds_newest_first_by_role_and_variant(capfd, lab):
    assert cli(capfd, "archive", "list")[1].strip() == (
        "no builds in current (a command keeps its build with archive_flash or archive_info)")
    for argv in (("build", "small"), ("broken",), ("build", "small")):
        cli(capfd, "run", *argv)
    old, new = kept("sensor", "small")
    (old / "build.json").write_text("{not json")
    code, out, err = cli(capfd, "archive", "list")
    lines = out.splitlines()
    assert code == EXIT_OK and len(lines) == 5
    assert lines[0].startswith("no-role/no-variant (1, ") and lines[0].endswith(" MiB):")
    assert lines[1].split()[2:4] == ["broken", "failed"]
    assert lines[2].startswith("sensor/small (2, ") and lines[2].endswith(" MiB):")
    assert lines[3].split()[2:4] == ["build", "ok"]  # the newest first
    assert lines[4].startswith(f"  {old.name}  build.json unreadable  ")
    rows = json.loads(cli(capfd, "--json", "archive", "list")[1])
    [broken] = kept(None, None)
    assert [(r["role"], r["variant"], r["id"]) for r in rows] == [
        ("no-role", "no-variant", broken.name), ("sensor", "small", new.name), ("sensor", "small", old.name)]
    assert rows[1]["command"] == "build" and rows[1]["result"] == "ok" and rows[1]["path"] == str(new)
    assert rows[1]["size"] == sum(p.stat().st_size for p in new.rglob("*") if p.is_file())
    assert (rows[2]["time"], rows[2]["command"], rows[2]["result"]) == (None, None, None)


@pytest.mark.parametrize("entry, message", [
    ('archive_flash = "image.bin"', "archive_flash is a list of files"),
    ('archive_info = ["{nope}/x"]', "unknown value {nope}"),
])
def test_wrong_files_of_the_archive_are_an_error_of_the_file(capfd, home, entry, message):
    (home / "work" / "familiar.toml").write_text(
        f'[familiar]\nformat = "v1"\n\n[[commands]]\nname = "build"\nrun = ["true"]\n{entry}\n')
    code, out, err = cli(capfd, "run", "build")
    assert code == EXIT_CONFIG and message in err
