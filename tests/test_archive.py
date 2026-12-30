# SPDX-License-Identifier: Apache-2.0
"""The archive: a command with archive_flash or archive_info keeps every build (familiar run), familiar archive info,
familiar config path archive."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from familiar import actions
from familiar.archive import snapshot, store, tags, transfer
from familiar.cli.main import main
from familiar.common import log, paths
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_USAGE, FamiliarError, UsageError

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

[[commands]]
name = "install"
variant = "app"
needs = "{builds}/{app.name}/image.bin"
run = ["sh", "-c", "cat \\"$0\\" > installed.txt", "{file}"]
archive_info = ["{builds}/{app.name}/image.bin"]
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
    assert record["exit_code"] == 0 and record["tag"] is None and record["role"] == "sensor"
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


def test_a_build_kept_with_tag_has_it_and_one_with_an_empty_tag_has_none(capfd, lab):
    code, out, err = cli(capfd, "run", "build", "small", "--tag", "v0.1.0-rc1")
    assert code == EXIT_OK and "build small: kept in the archive (tag v0.1.0-rc1): " in err
    assert cli(capfd, "run", "build", "small", "--tag", "")[0] == EXIT_OK
    tagged, untagged = kept("sensor", "small")
    assert json.loads((tagged / "build.json").read_text())["tag"] == "v0.1.0-rc1"
    assert json.loads((untagged / "build.json").read_text())["tag"] is None
    lines = cli(capfd, "archive", "list")[1].splitlines()
    assert lines[1].split()[:4] == [untagged.name, "build", "ok", "-"]
    assert lines[2].split()[:4] == [tagged.name, "build", "ok", "v0.1.0-rc1"]


def test_tag_is_only_for_a_command_that_keeps_its_build(capfd, lab):
    code, out, err = cli(capfd, "run", "plain", "--tag", "v0.1.0")
    assert code == EXIT_USAGE and "--tag is for a command that keeps its build" in err and "'plain'" in err


def test_a_tag_with_a_control_character_is_refused_and_nothing_runs(capfd, lab, home):
    code, out, err = cli(capfd, "run", "build", "small", "--tag", "v1\x1b[2J")
    assert code == EXIT_USAGE and "a tag cannot hold a control character (U+001B); nothing was done" in err
    assert "\x1b" not in err  # the tag itself is not shown
    assert kept("sensor", "small") == [] and not (home / "work" / "build" / "small").exists()


def test_a_tag_git_would_not_take_is_a_warning_and_kept_as_it_is(capfd, lab):
    code, out, err = cli(capfd, "run", "build", "small", "--tag", "v0.1 final", "--dry-run")
    warning = "WARNING: the tag 'v0.1 final' is not a name git takes for a tag (a space); it is kept as it is"
    assert code == EXIT_OK and warning in err and kept("sensor", "small") == []
    data = json.loads(cli(capfd, "--json", "run", "build", "small", "--tag", "v0.1 final", "--dry-run")[1])
    assert data["tag"] == "v0.1 final" and data["warnings"] == [warning]
    code, out, err = cli(capfd, "run", "build", "small", "--tag", "v0.1 final")
    assert code == EXIT_OK and warning in err
    [build] = kept("sensor", "small")
    assert json.loads((build / "build.json").read_text())["tag"] == "v0.1 final"


@pytest.mark.parametrize("tag, found", [
    ("v0.1.0", None), ("v0.1.0-rc1", None), ("release/v1", None), ("ela", None),
    ("a~b", "~"), ("a^b", "^"), ("a:b", ":"), ("a?", "?"), ("a*", "*"), ("a[1]", "["), ("a\\b", "\\"),
    ("a..b", ".."), ("a@{1}", "@{"), ("a//b", "//"), ("@", "only @"), ("-rc", "it starts with -"),
    (".hidden", "it starts with ."), ("v1.", "it ends with ."), ("v1/", "it ends with /"),
    ("a/.b", "a part after / starts with ."), ("v1.lock", "it or a part before / ends with .lock"),
])
def test_the_rules_of_git_for_a_tag_are_warnings(tag, found):
    warnings = tags.check(tag)
    assert warnings == [] if found is None else (len(warnings) == 1 and f"({found}" in warnings[0])


@pytest.mark.parametrize("char", ["\n", "\t", "\x7f", "\x9b", "\u202e", "\u2028"])
def test_control_characters_in_a_tag_are_refused(char):
    with pytest.raises(UsageError, match="control character"):
        tags.check(f"v1{char}")


def test_a_variant_without_a_role_and_a_command_without_a_variant_have_folders_of_their_own(capfd, lab):
    assert cli(capfd, "run", "build", "big")[0] == EXIT_OK
    assert len(kept(None, "big")) == 1 and kept(None, "big")[0].parent.parent.name == store.NO_ROLE
    assert cli(capfd, "run", "broken")[0] == EXIT_FAILED
    [build] = kept(None, None)
    record = json.loads((build / "build.json").read_text())
    assert build.parent.name == store.NO_VARIANT
    assert (record["result"], record["exit_code"], record["variant"]) == ("failed", 3, None)  # every result is kept
    assert (build / "files" / "half.bin").read_text() == "half\n"


def test_the_id_of_a_build_starts_with_its_variant(capfd, lab):
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "broken")
    [small], [broken] = kept("sensor", "small"), kept(None, None)
    assert small.name.startswith("small-") and broken.name.startswith("no-variant-")
    assert store.record(small)["id"] == small.name


def test_a_variant_name_of_several_sets_gets_its_set_in_the_id(capfd, home):
    path = home / "work" / "familiar.toml"
    path.write_text(LAB + '\n[[variants.other]]\nname = "big"\n')
    assert cli(capfd, "config", "trust", "--yes")[0] == EXIT_OK
    assert cli(capfd, "run", "build", "big")[0] == EXIT_OK
    assert kept(None, "big")[0].name.startswith("app.big-")
    assert cli(capfd, "run", "build", "small")[0] == EXIT_OK
    assert kept("sensor", "small")[0].name.startswith("small-")  # only one set has it


class _Frozen(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 28, 14, 2, 11)


def test_builds_of_the_same_second_get_a_number_and_a_folder_of_their_own(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "datetime", _Frozen)
    where = tmp_path / "current" / "no-role" / "small"
    names = []
    for _ in range(10):
        temp, name = snapshot.start(tmp_path, where, "small")
        temp.rename(where / name)
        names.append(name)
    assert names[:2] == ["small-2026-12-28T14-02-11", "small-2026-12-28T14-02-11-2"]
    assert store.builds(where) == names  # -10 after -9, the oldest first
    (where / ".small-2026-12-28T14-02-11-11.partial").mkdir()  # taken by another build running now
    temp, name = snapshot.start(tmp_path, where, "small")
    assert name == "small-2026-12-28T14-02-11-12" and temp.is_dir()


def test_a_name_of_the_same_second_is_never_given_again_after_the_oldest_is_gone(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "datetime", _Frozen)
    where = tmp_path / "current" / "no-role" / "small"
    for _ in range(3):
        temp, name = snapshot.start(tmp_path, where, "small")
        temp.rename(where / name)
    assert store.trim(where, 2) == ["small-2026-12-28T14-02-11"]
    temp, name = snapshot.start(tmp_path, where, "small")
    assert name == "small-2026-12-28T14-02-11-4"  # not the first one again: it would be the oldest, and go
    (where / ".small-2026-12-28T14-02-11-7.removing").mkdir()  # being removed now
    (where / "small-2026-12-28T14-02-11-x").mkdir()  # not a number: not of this second
    assert snapshot.start(tmp_path, where, "small")[1] == "small-2026-12-28T14-02-11-8"


def test_the_end_of_a_log_is_read_from_its_end_without_the_colours(tmp_path):
    path = tmp_path / "build.log"
    path.write_text("".join(f"line {n}\n" for n in range(1, 20000)) + "\x1b[32mgreen\x1b[0m and \x07bell\n")
    found, more = actions.act_archive.log_tail(path)
    assert len(found) == 500 and more and found[0] == "line 19501" and found[-1] == "green and ?bell"
    short = tmp_path / "short.log"
    short.write_text("one\ntwo\n")
    assert actions.act_archive.log_tail(short) == (["one", "two"], False)
    with pytest.raises(FamiliarError, match="nope.log cannot be read"):
        actions.act_archive.log_tail(tmp_path / "nope.log")


def test_a_name_of_the_same_second_in_another_folder_of_the_same_builds_is_not_given_again(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "datetime", _Frozen)
    where = tmp_path / "current" / "no-role" / "small"
    run = tmp_path / "pipelines" / "check" / "run.check-2026-12-28T14-02-11" / "builds" / "no-role" / "small"
    (run / "small-2026-12-28T14-02-11-3").mkdir(parents=True)  # a build of a run, of the same second
    temp, name = snapshot.start(tmp_path, where, "small", [run, tmp_path / "not-there"])
    assert name == "small-2026-12-28T14-02-11-4"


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
    assert "command build (familiar.toml:14):" in out and "command install (familiar.toml:32):" in out
    assert ("flash from the archive (familiar archive flash ID|latest COMMAND):\n"
            "  install (familiar.toml:32): its {file} is the copy of {builds}/{app.name}/image.bin\n") in out
    cli(capfd, "run", "build", "small")
    data = json.loads(cli(capfd, "--json", "archive", "info")[1])
    [build] = kept("sensor", "small")
    size = sum(p.stat().st_size for p in build.rglob("*") if p.is_file())
    assert data["problem"] is None and data["project"] == "Imp Lab" and data["size"] == size
    assert data["project_folder"] == str(top / "Imp-Lab") and data["project_size"] == size
    assert data["current"] == {"folder": str(top / "Imp-Lab" / "current"), "limit": store.LIMIT, "size": size,
                               "builds": [{"role": "sensor", "variant": "small", "builds": 1, "size": size}]}
    assert [c["name"] for c in data["commands"]] == ["build", "broken", "install"]
    assert data["commands"][0]["source"] == {"file": str(lab), "line": 14} and data["source"] is None
    assert data["flash_commands"] == [{"name": "install", "needs": "{builds}/{app.name}/image.bin",
                                       "source": {"file": str(lab), "line": 32}}]


def test_archive_info_says_where_the_folder_is_set(capfd, lab, home):
    mine = home / "mine"
    mine.mkdir()
    user_config(home, f'[archive]\nfolder = "{mine}"\n')
    assert f"archive folder: {mine} (from config.toml:5), " in cli(capfd, "archive", "info")[1]
    data = json.loads(cli(capfd, "--json", "archive", "info")[1])
    config = home / "config" / "familiar" / "config.toml"
    assert data["from"] == "user config" and data["source"] == {"file": str(config), "line": 5}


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
    [broken] = kept(None, None)
    assert lines[1].split()[:4] == [broken.name, "broken", "failed", "-"]  # ID, command, result, tag
    assert lines[2].startswith("sensor/small (2, ") and lines[2].endswith(" MiB):")
    assert lines[3].split()[:4] == [new.name, "build", "ok", "-"]  # the newest first, no tag
    assert lines[4].split()[:3] == [old.name, "build.json", "unreadable"]
    rows = json.loads(cli(capfd, "--json", "archive", "list")[1])
    assert [(r["role"], r["variant"], r["id"]) for r in rows] == [
        ("no-role", "no-variant", broken.name), ("sensor", "small", new.name), ("sensor", "small", old.name)]
    assert rows[1]["command"] == "build" and rows[1]["result"] == "ok" and rows[1]["path"] == str(new)
    assert rows[1]["size"] == sum(p.stat().st_size for p in new.rglob("*") if p.is_file())
    assert rows[1]["tag"] is None
    assert (rows[2]["time"], rows[2]["command"], rows[2]["result"], rows[2]["tag"]) == (None, None, None, None)


def _edit_record(build, **changes):
    record = json.loads((build / "build.json").read_text())
    (build / "build.json").write_text(json.dumps(dict(record, **changes)))


def test_a_kept_build_is_run_with_its_copy_as_file_and_keeps_no_new_build(capfd, lab, home, open_ctx):
    assert cli(capfd, "run", "build", "small")[0] == EXIT_OK
    [build] = kept("sensor", "small")
    (home / "work" / "build" / "small" / "image.bin").write_text("new\n")  # built again since
    assert cli(capfd, "run", "install", "small")[0] == EXIT_OK  # without the archive: the file of needs
    assert (home / "work" / "installed.txt").read_text() == "new\n"
    builds = kept("sensor", "small")
    assert len(builds) == 2  # that run kept one too, with no copy to flash: latest is not that one
    for ident in (build.name, "latest"):
        ctx = open_ctx()
        chosen = actions.act_archive.choose(ctx, ident, "install")
        assert (chosen.id, chosen.file, chosen.warnings) == (build.name, build / "files" / "image.bin", ())
        planned = actions.act_run.plan(ctx, "install", build=chosen)
        assert planned.variant.name == "small" and planned.label == f"install small (build {build.name})"
        assert actions.act_run.dry_run(ctx, planned)["file"] == str(chosen.file)
        assert actions.act_run.run(ctx, planned).status == "ok"
        assert (home / "work" / "installed.txt").read_text() == "image\n"  # the copy kept in the archive
    assert kept("sensor", "small") == builds  # a run from the archive keeps no new build
    text = log.path_of("default").read_text()
    assert f"run: install small (build {build.name}) (1 step), from the archive" in text
    assert str(build) not in text  # the path only with --debug


def test_a_build_that_does_not_fit_the_command_is_refused(capfd, lab, open_ctx):
    for argv in (("build", "small"), ("build", "big"), ("broken",)):
        cli(capfd, "run", *argv)
    [small], [big], [broken] = kept("sensor", "small"), kept(None, "big"), kept(None, None)
    ctx = open_ctx()
    choose = actions.act_archive.choose
    with pytest.raises(UsageError, match="no build nope in current or in the archive; see: familiar archive list"):
        choose(ctx, "nope", "install")
    with pytest.raises(UsageError, match="command 'plain' cannot flash from the archive"):
        choose(ctx, small.name, "plain")
    with pytest.raises(UsageError, match=r"build no-variant-\S+ is of broken \(no variant\), not of a variant"):
        choose(ctx, broken.name, "install")
    with pytest.raises(UsageError, match=r"several builds fit \(big, small\): give the variant"):
        choose(ctx, "latest", "install")
    assert choose(ctx, "latest", "install", "big").id == big.name
    with pytest.raises(UsageError, match="no variant 'huge'"):
        choose(ctx, "latest", "install", "huge")
    with pytest.raises(UsageError, match=f"no build {small.name} in current"):
        choose(ctx, small.name, "install", "big")  # the ID of another variant than the one given
    for ident in ("../current", ".", "..", "sensor/small", ""):  # only the name of a build folder
        with pytest.raises(UsageError, match="in current or in the archive; see: familiar archive list"):
            choose(ctx, ident, "install")
    entry = json.loads((small / "build.json").read_text())["flash"][0]
    _edit_record(small, flash=[dict(entry, name="../../../../../../familiar.toml")])  # a build.json changed by hand
    with pytest.raises(UsageError, match=rf"build {small.name} has no image.bin \(its files: image.bin\)"):
        choose(ctx, small.name, "install")
    _edit_record(small, flash=[])
    with pytest.raises(UsageError, match=rf"build {small.name} has no image.bin \(its files: image.bin\)"):
        choose(ctx, small.name, "install")


def test_the_commands_that_can_flash_a_build_are_those_choose_takes(capfd, lab, open_ctx):
    for argv in (("build", "small"), ("broken",)):
        cli(capfd, "run", *argv)
    [small], [broken] = kept("sensor", "small"), kept(None, None)
    ctx = open_ctx()
    flash_commands = actions.act_archive.flash_commands
    assert flash_commands(ctx, small) == ["install"]  # needs and {file}; plain and build cannot flash
    assert flash_commands(ctx, broken) == []  # no variant: not a build of install
    _edit_record(small, flash=[])  # no copy of image.bin
    assert flash_commands(ctx, small) == []
    (small / "build.json").write_text("{")
    with pytest.raises(UsageError, match=f"build {small.name}: its build.json cannot be read"):
        flash_commands(ctx, small)


def test_a_failed_build_or_a_changed_copy_is_a_warning_and_the_user_decides(capfd, lab, home, open_ctx):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    _edit_record(build, result="failed")
    (build / "files" / "image.bin").write_text("changed\n")
    ctx = open_ctx(False)
    chosen = actions.act_archive.choose(ctx, build.name, "install")
    assert [w.split(":")[0] for w in chosen.warnings] == ["WARNING", "WARNING"]
    assert f"build {build.name} ended failed" in chosen.warnings[0]
    assert "image.bin in the archive is not the file that was kept" in chosen.warnings[1]
    planned = actions.act_run.plan(ctx, "install", build=chosen)
    with pytest.raises(FamiliarError, match="nothing was done"):
        actions.act_run.run(ctx, planned)
    assert ctx.ui.asked == [(f"Run {planned.label} all the same?", list(chosen.warnings))]
    assert not (home / "work" / "installed.txt").exists()
    ctx = open_ctx()
    assert actions.act_run.run(ctx, actions.act_run.plan(ctx, "install", build=chosen), yes=True).status == "ok"
    assert (home / "work" / "installed.txt").read_text() == "changed\n"
    assert "archive: WARNING: image.bin in the archive is not the file" in log.path_of("default").read_text()


def test_archive_flash_runs_the_command_with_the_copy_of_a_build(capfd, lab, home):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    (home / "work" / "build" / "small" / "image.bin").write_text("new\n")
    code, out, err = cli(capfd, "archive", "flash", "latest", "install", "--dry-run")
    copy = build / "files" / "image.bin"
    assert code == EXIT_OK and out.startswith(f"build {build.name}: {copy}\nin ")
    data = json.loads(cli(capfd, "--json", "archive", "flash", build.name, "install", "small", "--dry-run")[1])
    assert (data["build"], data["file"], data["variant"], data["warnings"]) == (build.name, str(copy), "small", [])
    assert not (home / "work" / "installed.txt").exists()
    assert cli(capfd, "archive", "flash", build.name, "install")[0] == EXIT_OK
    assert (home / "work" / "installed.txt").read_text() == "image\n"
    copy.write_text("changed\n")
    code, out, err = cli(capfd, "archive", "flash", "latest", "install", "--yes")
    assert code == EXIT_OK and "WARNING: image.bin in the archive is not the file that was kept" in err
    code, out, err = cli(capfd, "archive", "flash", "latest", "plain")
    assert code != EXIT_OK and "command 'plain' cannot flash from the archive" in err


@pytest.mark.parametrize("entry, message", [
    ('archive_flash = "image.bin"', "archive_flash is a list of files"),
    ('archive_info = ["{nope}/x"]', "unknown value {nope}"),
])
def test_wrong_files_of_the_archive_are_an_error_of_the_file(capfd, home, entry, message):
    (home / "work" / "familiar.toml").write_text(
        f'[familiar]\nformat = "v1"\n\n[[commands]]\nname = "build"\nrun = ["true"]\n{entry}\n')
    code, out, err = cli(capfd, "run", "build")
    assert code == EXIT_CONFIG and message in err


def archived(role, variant):
    """The folder of a role and variant in the part archive of Imp Lab."""
    return store.builds_dir(store.default_folder(), "Imp Lab", role, variant, store.ARCHIVE)


def test_a_build_copied_to_the_archive_part_is_the_same_checked_and_private(capfd, lab):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    top, where = store.default_folder(), archived("sensor", "small")
    copy = transfer.copy(build, where, top)
    assert copy == where / build.name and build.is_dir()  # a copy, with the same ID; current keeps its own
    files = sorted(p.relative_to(build) for p in build.rglob("*"))
    assert sorted(p.relative_to(copy) for p in copy.rglob("*")) == files
    assert all((copy / f).read_bytes() == (build / f).read_bytes() for f in files if (build / f).is_file())
    for path in [copy, *copy.rglob("*")]:
        assert path.stat().st_mode & 0o777 == (0o700 if path.is_dir() else 0o600)
    assert [p.name for p in where.iterdir()] == [build.name]  # nothing half made is left
    assert store.find(top, "Imp Lab", build.name, store.ARCHIVE) == [("sensor", "small", copy)]
    assert store.count(top, "Imp Lab", store.ARCHIVE)[0]["builds"] == 1 and transfer.damaged(copy) == []
    with pytest.raises(store.ArchiveError, match=f"{build.name} is there already"):
        transfer.copy(build, where, top)


def test_a_copy_that_is_not_the_same_or_holds_a_link_leaves_nothing(capfd, lab, monkeypatch):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    top, where = store.default_folder(), archived("sensor", "small")
    real = snapshot.copy_file

    def changed_on_the_way(source, target):
        digest = real(source, target)
        with target.open("ab") as f:
            f.write(b"x")
        return digest

    monkeypatch.setattr(transfer, "copy_file", changed_on_the_way)
    with pytest.raises(store.ArchiveError, match="the copy is not the same as the file"):
        transfer.copy(build, where, top)
    assert list(where.iterdir()) == []
    monkeypatch.setattr(transfer, "copy_file", real)
    (build / "files" / "other.bin").symlink_to(build / "build.json")
    with pytest.raises(store.ArchiveError, match="other.bin is a link"):
        transfer.copy(build, where, top)
    assert list(where.iterdir()) == []


def test_the_copies_that_are_not_what_build_json_says_are_named(capfd, lab):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    assert transfer.damaged(build) == []  # runners.yaml is missing: written down so, not damaged
    (build / "files" / "image.bin").write_text("changed\n")
    (build / "config" / ".config").unlink()
    assert transfer.damaged(build) == ["image.bin", ".config"]


def test_a_removed_build_is_gone_whole_and_only_a_build_folder_is_removed(capfd, lab, home):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    store.remove(build)
    assert list(build.parent.iterdir()) == []  # no .removing left
    link = build.parent / "linked"
    link.symlink_to(home / "work", target_is_directory=True)
    for wrong in (link, build):  # a link, and what is not there
        with pytest.raises(store.ArchiveError, match="is not the folder of a build"):
            store.remove(wrong)
    assert (home / "work" / "familiar.toml").is_file()


def test_archive_add_copies_builds_and_says_which_are_there_already(capfd, lab, home):
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "small")
    old, new = kept("sensor", "small")
    code, out, err = cli(capfd, "archive", "add", old.name, new.name, "--dry-run")
    assert code == EXIT_OK and out.splitlines()[-1].startswith("would copy 2 build(s) to the archive, ")
    assert out.splitlines()[0].split()[:3] == [old.name, "sensor/small", "ok"]
    assert not archived("sensor", "small").exists()
    code, out, err = cli(capfd, "archive", "add", old.name)
    assert code == EXIT_OK and out.splitlines()[-1].startswith("copied 1 build(s) to the archive, ")
    assert (archived("sensor", "small") / old.name).is_dir() and old.is_dir()  # current keeps its own
    code, out, err = cli(capfd, "archive", "add", old.name, new.name, old.name)
    assert code == EXIT_OK and f"{old.name}: in the archive already, nothing to copy" in err
    assert out.splitlines()[-1].startswith("copied 1 build(s)") and (archived("sensor", "small") / new.name).is_dir()
    assert cli(capfd, "archive", "add", new.name)[1].strip() == "nothing to copy"
    code, out, err = cli(capfd, "archive", "add", "nope")
    assert code == EXIT_USAGE and "no build nope in current; see: familiar archive list" in err
    assert cli(capfd, "archive", "add")[0] == EXIT_USAGE
    text = log.path_of("default").read_text()
    assert f"archive: {old.name} added" in text and str(home) not in text  # the path only with --debug


def test_archive_add_warns_of_a_changed_copy_and_the_user_decides(capfd, lab):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    (build / "files" / "image.bin").write_text("changed\n")
    warning = f"WARNING: {build.name}: image.bin in current is not the file that was kept"
    assert warning in cli(capfd, "archive", "add", build.name, "--dry-run")[2]
    code, out, err = cli(capfd, "archive", "add", build.name)  # no terminal, no --yes: not asked, not done
    assert code != EXIT_OK and warning in err and not archived("sensor", "small").exists()
    code, out, err = cli(capfd, "archive", "add", build.name, "--yes")
    assert code == EXIT_OK and warning in err and (archived("sensor", "small") / build.name).is_dir()
    assert f"archive: {warning}" in log.path_of("default").read_text()


def fixed_free(monkeypatch, free):
    """The disk has free bytes free; the folders it was asked about, in a list."""
    asked = []

    def usage(folder):
        asked.append(Path(folder))
        return SimpleNamespace(free=free)

    monkeypatch.setattr(paths.shutil, "disk_usage", usage)
    return asked


def test_archive_info_says_how_much_is_free_on_the_disk_of_a_folder_not_made_yet(capfd, lab, monkeypatch):
    asked = fixed_free(monkeypatch, 5 * 2**30 + 2**29)
    top = store.default_folder()
    assert not top.exists()
    assert f"archive folder: {top} (from default), 0.0 MiB; free on its disk: 5.5 GiB" in cli(capfd, "archive",
                                                                                               "info")[1]
    assert json.loads(cli(capfd, "--json", "archive", "info")[1])["free"] == 5 * 2**30 + 2**29
    assert asked and all(folder.is_dir() and folder in top.parents for folder in asked)  # the nearest one there


def test_archive_add_warns_of_a_copy_larger_than_the_free_space_and_the_user_decides(capfd, lab, monkeypatch):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    fixed_free(monkeypatch, 1)
    warning = "WARNING: the copy takes 0.0 MiB, the disk of the archive has 0.0 GiB free: it may stop half way"
    assert warning in cli(capfd, "archive", "add", build.name, "--dry-run")[2]
    code, out, err = cli(capfd, "archive", "add", build.name)  # no terminal, no --yes: not asked, not done
    assert code != EXIT_OK and warning in err and not archived("sensor", "small").exists()
    code, out, err = cli(capfd, "archive", "add", build.name, "--yes")
    assert code == EXIT_OK and (archived("sensor", "small") / build.name).is_dir()


def test_a_build_that_cannot_be_copied_is_said_after_the_others(capfd, lab, open_ctx, monkeypatch):
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "big")
    [small], [big] = kept("sensor", "small"), kept(None, "big")
    real = transfer.copy

    def full_disk(source, where, top):
        if source == small:
            raise store.ArchiveError(f"{source.name} cannot be copied: No space left on device")
        return real(source, where, top)

    monkeypatch.setattr(transfer, "copy", full_disk)
    ctx = open_ctx()
    rows = actions.act_archive.plan_add(ctx, [small.name, big.name])
    with pytest.raises(FamiliarError, match=rf"not copied to the archive: {small.name} \(.*No space left on device\); "
                                            r"copied: 1 of 2"):
        actions.act_archive.add(ctx, rows)
    assert (archived(None, "big") / big.name).is_dir() and not archived("sensor", "small").exists()


def test_archive_remove_from_current_and_from_the_archive_warns_of_the_last_copy(capfd, lab):
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "small")
    old, new = kept("sensor", "small")
    cli(capfd, "archive", "add", old.name)
    not_kept = f"WARNING: {new.name} is not in the archive: it goes for good; keep it first with familiar archive add"
    code, out, err = cli(capfd, "archive", "remove", new.name, "--dry-run")
    assert code == EXIT_OK and out.splitlines()[-1].startswith("would remove 1 build(s) from current, ")
    assert not_kept in err and new.is_dir()
    rows = json.loads(cli(capfd, "--json", "archive", "remove", old.name, new.name, "--dry-run")[1])
    assert [(r["id"], r["last_copy"]) for r in rows] == [(old.name, False), (new.name, True)]
    code, out, err = cli(capfd, "archive", "remove", old.name, new.name)  # no terminal, no --yes: not asked
    assert code != EXIT_OK and old.is_dir() and new.is_dir()
    code, out, err = cli(capfd, "archive", "remove", old.name, "--yes")
    assert code == EXIT_OK and out.strip().startswith("removed 1 build(s) from current, ") and "WARNING" not in err
    assert not old.exists() and (archived("sensor", "small") / old.name).is_dir()  # its copy stays
    code, out, err = cli(capfd, "archive", "remove", old.name, "--yes")
    assert code == EXIT_USAGE and f"no build {old.name} in current" in err
    code, out, err = cli(capfd, "archive", "remove", old.name, "--archived", "--yes")
    assert code == EXIT_OK and f"WARNING: {old.name} is the last copy (it is not in current): it goes for good" in err
    assert not archived("sensor", "small").joinpath(old.name).exists()
    code, out, err = cli(capfd, "archive", "remove", new.name, "--yes")
    assert code == EXIT_OK and not_kept in err  # --yes: the warning is shown all the same
    assert list(new.parent.iterdir()) == [] and list(archived("sensor", "small").iterdir()) == []  # nothing half gone
    text = log.path_of("default").read_text()
    assert f"archive: {old.name} removed from current" in text
    assert f"archive: {new.name} removed from current, the last copy" in text
    assert f"archive: {old.name} removed from the archive, the last copy" in text


def test_a_build_that_cannot_be_removed_is_said_after_the_others(capfd, lab, open_ctx, monkeypatch):
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "big")
    [small], [big] = kept("sensor", "small"), kept(None, "big")
    real = store.remove

    def busy(entry):
        if entry == small:
            raise store.ArchiveError(f"{entry.name} cannot be removed: Permission denied")
        real(entry)

    monkeypatch.setattr(store, "remove", busy)
    ctx = open_ctx()
    rows = actions.act_archive.plan_remove(ctx, [small.name, big.name])
    with pytest.raises(FamiliarError, match=rf"not removed from current: {small.name} \(.*Permission denied\); "
                                            r"removed: 1 of 2"):
        actions.act_archive.remove(ctx, rows, yes=True)
    assert small.is_dir() and not big.exists()


def test_archive_list_shows_either_part_and_whether_the_other_has_a_copy(capfd, lab):
    assert cli(capfd, "archive", "list", "--archived")[1].strip() == (
        "no builds in the archive (familiar archive add ID copies one of current there)")
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "small")
    old, new = kept("sensor", "small")
    cli(capfd, "archive", "add", old.name)
    lines = cli(capfd, "archive", "list")[1].splitlines()
    assert lines[1].split()[0] == new.name and lines[1].endswith(" -")
    assert lines[2].split()[0] == old.name and lines[2].endswith(" archived")
    lines = cli(capfd, "archive", "list", "--archived")[1].splitlines()
    assert lines[0].startswith("sensor/small (1, ") and lines[1].split()[:4] == [old.name, "build", "ok", "-"]
    assert lines[1].endswith(" in current")
    rows = json.loads(cli(capfd, "--json", "archive", "list")[1])
    assert [(r["id"], r["in_current"], r["in_archive"]) for r in rows] == [(new.name, True, False),
                                                                          (old.name, True, True)]
    cli(capfd, "archive", "remove", old.name, "--yes")
    [row] = json.loads(cli(capfd, "--json", "archive", "list", "--archived")[1])
    assert (row["id"], row["in_current"], row["in_archive"]) == (old.name, False, True)
    assert cli(capfd, "archive", "list", "--archived")[1].splitlines()[1].endswith(" -")
    code, out, err = cli(capfd, "archive", "remove", "nope", "--archived")
    assert code == EXIT_USAGE and "no build nope in the archive; see: familiar archive list --archived" in err


def test_archive_info_shows_the_archive_part_too(capfd, lab):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    cli(capfd, "archive", "add", build.name)
    code, out, err = cli(capfd, "archive", "info")
    top = store.default_folder()
    assert f"archive:        {top / 'Imp-Lab' / 'archive'}, " in out
    assert "  the builds you keep for good: copies of builds of current (familiar archive add); no limit" in out
    assert "builds in the archive: 1\n  sensor/small  1  " in out
    data = json.loads(cli(capfd, "--json", "archive", "info")[1])
    size = sum(p.stat().st_size for p in build.rglob("*") if p.is_file())
    assert data["archive"] == {"folder": str(top / "Imp-Lab" / "archive"), "size": size,
                               "builds": [{"role": "sensor", "variant": "small", "builds": 1, "size": size}]}


def test_a_build_only_in_the_archive_is_flashed_from_there(capfd, lab, home):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    cli(capfd, "archive", "add", build.name)
    cli(capfd, "archive", "remove", build.name, "--yes")
    copy = archived("sensor", "small") / build.name / "files" / "image.bin"
    data = json.loads(cli(capfd, "--json", "archive", "flash", build.name, "install", "--dry-run")[1])
    assert (data["build"], data["file"]) == (build.name, str(copy))
    assert cli(capfd, "archive", "flash", build.name, "install")[0] == EXIT_OK
    assert (home / "work" / "installed.txt").read_text() == "image\n"
    code, out, err = cli(capfd, "archive", "flash", "latest", "install")  # latest: only of current
    assert code == EXIT_USAGE and "no build in current fits 'install'" in err
    code, out, err = cli(capfd, "archive", "flash", "nope", "install")
    assert code == EXIT_USAGE and "no build nope in current or in the archive" in err


def test_a_build_taken_away_from_current_that_is_in_the_archive_is_said_so(capfd, lab, monkeypatch):
    monkeypatch.setattr(store, "LIMIT", 1)
    cli(capfd, "run", "build", "small")
    [first] = kept("sensor", "small")
    cli(capfd, "archive", "add", first.name)
    err = cli(capfd, "run", "build", "small")[2]
    assert (f"the oldest builds of sensor/small taken away from current (more than 1): {first.name} "
            "(it is in the archive)") in err
    assert (archived("sensor", "small") / first.name).is_dir()


def test_archive_tag_tags_every_copy_and_takes_the_tag_away(capfd, lab):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    cli(capfd, "archive", "add", build.name)
    copy = archived("sensor", "small") / build.name
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1.0")
    assert code == EXIT_OK and out.strip() == f"tagged {build.name} v0.1.0 (was none) in current and the archive"
    for path in (build, copy):
        assert json.loads((path / "build.json").read_text())["tag"] == "v0.1.0"
        assert not (path / ".build.json.partial").exists() and transfer.damaged(path) == []
    assert cli(capfd, "archive", "list")[1].splitlines()[1].split()[3] == "v0.1.0"
    assert f"archive: {build.name} tagged v0.1.0 (was none) in current and the archive" in (
        log.path_of("default").read_text())
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1.0")
    assert code == EXIT_OK and f"{build.name}: tagged v0.1.0 already, nothing to change" in err
    assert out.strip() == "nothing to change"
    code, out, err = cli(capfd, "archive", "tag", build.name, "")
    assert code == EXIT_OK and out.strip() == (
        f"took the tag away from {build.name} (was v0.1.0) in current and the archive")
    assert [json.loads((p / "build.json").read_text())["tag"] for p in (build, copy)] == [None, None]
    assert f"archive: {build.name} untagged (was v0.1.0)" in log.path_of("default").read_text()
    assert f"{build.name}: has no tag already" in cli(capfd, "archive", "tag", build.name, "")[2]


def test_archive_tag_dry_run_changes_nothing_and_a_build_only_in_the_archive_is_tagged_there(capfd, lab):
    cli(capfd, "run", "build", "small", "--tag", "dev")
    [build] = kept("sensor", "small")
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1.0", "--dry-run")
    assert code == EXIT_OK and out.strip() == f"would tag {build.name} v0.1.0 (was dev) in current"
    assert json.loads((build / "build.json").read_text())["tag"] == "dev"
    rows = json.loads(cli(capfd, "--json", "archive", "tag", build.name, "v0.1.0", "--dry-run")[1])
    assert [(r["part"], r["was"], r["tag"]) for r in rows] == [("current", "dev", "v0.1.0")]
    cli(capfd, "archive", "add", build.name)
    assert cli(capfd, "archive", "remove", build.name, "--yes")[0] == EXIT_OK
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1.0")
    assert code == EXIT_OK and out.strip() == f"tagged {build.name} v0.1.0 (was dev) in the archive"


def test_archive_tag_of_an_unknown_build_a_control_character_or_an_unreadable_build_json_changes_nothing(
        capfd, lab):
    cli(capfd, "run", "build", "small")
    [build] = kept("sensor", "small")
    code, out, err = cli(capfd, "archive", "tag", "nope", "v0.1.0")
    assert code == EXIT_USAGE and "no build nope in current or in the archive" in err
    code, out, err = cli(capfd, "archive", "tag", build.name, "v1\x1b[2J")
    assert code == EXIT_USAGE and "control character (U+001B)" in err and "\x1b" not in err
    assert json.loads((build / "build.json").read_text())["tag"] is None
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1 final")
    assert code == EXIT_OK and "WARNING: the tag 'v0.1 final' is not a name git takes for a tag (a space)" in err
    (build / "build.json").write_text("{not json")
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.2.0")
    assert code != EXIT_OK and f"{build.name}: the build.json in current cannot be read; nothing was tagged" in err
    assert (build / "build.json").read_text() == "{not json"


def test_latest_with_a_tag_is_the_newest_of_that_tag_in_either_part(capfd, lab, open_ctx):
    cli(capfd, "run", "build", "small", "--tag", "v0.1.0")
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "big", "--tag", "v0.2.0")
    old, new = kept("sensor", "small")
    ctx = open_ctx()
    choose = actions.act_archive.choose
    assert choose(ctx, "latest", "install", "small").id == new.name  # without a tag: the newest
    chosen = choose(ctx, "latest", "install", tag="v0.1.0")  # one variant has a build of that tag
    assert (chosen.id, chosen.path) == (old.name, old)
    cli(capfd, "archive", "add", old.name)
    assert choose(ctx, "latest", "install", tag="v0.1.0").path == old  # in both parts: once, current first
    cli(capfd, "archive", "remove", old.name, "--yes")
    assert choose(ctx, "latest", "install", tag="v0.1.0").path == archived("sensor", "small") / old.name
    with pytest.raises(UsageError, match="no build tagged v9 in current or in the archive fits 'install'; see: "
                                         "familiar archive list --tag v9"):
        choose(ctx, "latest", "install", tag="v9")
    with pytest.raises(UsageError, match="--tag goes with latest"):
        choose(ctx, new.name, "install", tag="v0.1.0")
    with pytest.raises(UsageError, match="control character"):
        choose(ctx, "latest", "install", tag="v\x1b")
    code, out, err = cli(capfd, "archive", "flash", "latest", "install", "--tag", "v0.2.0", "--dry-run")
    assert code == EXIT_OK and out.splitlines()[0].startswith(f"build {kept(None, 'big')[0].name}: ")


def test_archive_list_with_a_tag_shows_only_the_builds_of_that_tag(capfd, lab):
    cli(capfd, "run", "build", "small", "--tag", "v0.1.0")
    cli(capfd, "run", "build", "small")
    tagged, untagged = kept("sensor", "small")
    lines = cli(capfd, "archive", "list", "--tag", "v0.1.0")[1].splitlines()
    assert lines[0].startswith("sensor/small (1, ") and lines[1].split()[:4] == [tagged.name, "build", "ok", "v0.1.0"]
    rows = json.loads(cli(capfd, "--json", "archive", "list", "--tag", "v0.1.0")[1])
    assert [r["id"] for r in rows] == [tagged.name]
    assert cli(capfd, "archive", "list", "--tag", "v9")[1].strip() == "no builds tagged v9 in current"
    assert cli(capfd, "archive", "list", "--archived", "--tag", "v0.1.0")[1].strip() == (
        "no builds tagged v0.1.0 in the archive")
    cli(capfd, "archive", "add", tagged.name)
    lines = cli(capfd, "archive", "list", "--archived", "--tag", "v0.1.0")[1].splitlines()
    assert lines[1].split()[0] == tagged.name
    assert cli(capfd, "archive", "list", "--tag", "")[1].count("build  ok") == 2  # "": every build


def test_archive_add_with_a_tag_copies_every_build_of_current_of_that_tag(capfd, lab):
    cli(capfd, "run", "build", "small", "--tag", "v0.1.0-rc1")
    cli(capfd, "run", "build", "small")
    cli(capfd, "run", "build", "big", "--tag", "v0.1.0-rc1")
    small, other = kept("sensor", "small")
    [big] = kept(None, "big")
    code, out, err = cli(capfd, "archive", "add", "--tag", "v0.1.0-rc1", "--dry-run")
    assert code == EXIT_OK and out.splitlines()[-1].startswith("would copy 2 build(s) to the archive, ")
    code, out, err = cli(capfd, "archive", "add", "--tag", "v0.1.0-rc1")
    assert code == EXIT_OK and out.splitlines()[-1].startswith("copied 2 build(s) to the archive, ")
    assert (archived("sensor", "small") / small.name).is_dir() and (archived(None, "big") / big.name).is_dir()
    assert not (archived("sensor", "small") / other.name).exists()  # no tag: not copied
    code, out, err = cli(capfd, "archive", "add", "--tag", "v0.1.0-rc1")
    assert code == EXIT_OK and out.strip() == "nothing to copy" and f"{big.name}: in the archive already" in err
    code, out, err = cli(capfd, "archive", "add", other.name, "--tag", "v0.1.0-rc1")
    assert code == EXIT_USAGE and "give the IDs of builds or --tag, not both" in err
    code, out, err = cli(capfd, "archive", "add")
    assert code == EXIT_USAGE and "give the ID of a build, or --tag TAG" in err
    code, out, err = cli(capfd, "archive", "add", "--tag", "v9")
    assert code == EXIT_USAGE and "no build tagged v9 in current; see: familiar archive list --tag v9" in err


KEEP = '\n[archive]\nkeep = ["v?.?.?"]  # releases, not their candidates\n'


@pytest.fixture
def keeping(home, capfd):
    path = home / "work" / "familiar.toml"
    path.write_text(LAB + KEEP)
    assert cli(capfd, "config", "trust", "--yes")[0] == EXIT_OK
    return path


def test_a_build_ok_of_a_tag_of_archive_keep_goes_to_the_archive_by_itself(capfd, keeping):
    code, out, err = cli(capfd, "run", "build", "small", "--tag", "v0.1.0")
    [build] = kept("sensor", "small")
    assert code == EXIT_OK and (archived("sensor", "small") / build.name).is_dir()
    assert f"{build.name}: kept in the archive for good (tag v0.1.0 matches [archive] keep v?.?.?)" in err
    assert transfer.damaged(archived("sensor", "small") / build.name) == []
    assert f"archive: {build.name}: its tag matches [archive] keep" in log.path_of("default").read_text()
    cli(capfd, "run", "build", "small", "--tag", "v0.1.0-rc1")  # not a pattern of keep
    cli(capfd, "run", "build", "small")  # no tag
    assert len(kept("sensor", "small")) == 3 and store.builds(archived("sensor", "small")) == [build.name]
    code, out, err = cli(capfd, "run", "broken", "--tag", "v0.1.0")  # it failed: not by itself
    assert code != EXIT_OK and "for good" not in err and not archived(None, None).exists()


def test_archive_tag_with_a_tag_of_archive_keep_copies_the_build_to_the_archive(capfd, keeping):
    cli(capfd, "run", "build", "small", "--tag", "v0.1.0-rc1")
    cli(capfd, "run", "broken")
    [build], [broken] = kept("sensor", "small"), kept(None, None)
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1.0", "--dry-run")
    assert code == EXIT_OK and (f"{build.name} would be kept in the archive for good (tag v0.1.0 matches "
                                "[archive] keep v?.?.?)") in err
    assert not archived("sensor", "small").exists()
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.1.0")
    copy = archived("sensor", "small") / build.name
    assert code == EXIT_OK and copy.is_dir() and "kept in the archive for good" in err
    assert json.loads((copy / "build.json").read_text())["tag"] == "v0.1.0"  # the copy is made after the tag
    code, out, err = cli(capfd, "archive", "tag", build.name, "v0.2.0")  # in the archive already: tagged there
    assert code == EXIT_OK and "for good" not in err and out.strip().endswith("in current and the archive")
    code, out, err = cli(capfd, "archive", "tag", broken.name, "v0.1.0")  # it failed: not by itself
    assert code == EXIT_OK and "for good" not in err and not archived(None, None).exists()


def test_archive_info_shows_the_patterns_of_archive_keep_and_where_they_are(capfd, lab, home):
    out = cli(capfd, "archive", "info")[1]
    assert '  none by themselves: [archive] keep = ["v*.*.*"] in the project configuration does it' in out
    assert json.loads(cli(capfd, "--json", "archive", "info")[1])["keep"] == {"patterns": [], "source": None}
    lab.write_text(LAB + KEEP)
    cli(capfd, "config", "trust", "--yes")
    line = (LAB + KEEP).splitlines().index('keep = ["v?.?.?"]  # releases, not their candidates') + 1
    out = cli(capfd, "archive", "info")[1]
    assert f"  by themselves: the builds ok tagged v?.?.? ([archive] keep, familiar.toml:{line})" in out
    data = json.loads(cli(capfd, "--json", "archive", "info")[1])["keep"]
    assert data == {"patterns": ["v?.?.?"], "source": {"file": str(lab.resolve()), "line": line}}


@pytest.mark.parametrize("table, message", [
    ("[archive]\nkeep = \"v*\"\n", 'keep is a list of patterns of tags'),
    ("[archive]\nkeep = [\"\"]\n", 'keep is a list of patterns of tags'),
    ("[archive]\nkeep = [1]\n", 'keep is a list of patterns of tags'),
    ("[archive]\nfolder = \"x\"\n", "unknown key 'folder'"),
    ("[archive]\nkeep = [\"v\\u001b*\"]\n", r"a pattern cannot hold a control character \(U\+001B\)"),
    ("archive = 1\n", r"must be a table: \[archive\]"),
])
def test_a_wrong_archive_keep_is_an_error_of_the_project_file(capfd, home, table, message):
    path = home / "work" / "familiar.toml"
    path.write_text(table + LAB if table.startswith("archive =") else LAB + table)
    code, out, err = cli(capfd, "archive", "info")
    assert code == EXIT_CONFIG and re.search(message, err)
