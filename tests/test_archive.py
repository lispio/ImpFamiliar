# SPDX-License-Identifier: Apache-2.0
"""The archive: a command with archive_flash or archive_info keeps every build (familiar run), familiar archive info,
familiar config path archive."""

import hashlib
import json
from datetime import datetime

import pytest

from familiar import actions
from familiar.archive import snapshot, store
from familiar.cli.main import main
from familiar.common import log, paths
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, FamiliarError, UsageError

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
    assert lines[1].split()[:4] == [broken.name, "broken", "failed", "dev"]  # ID, command, result, tag
    assert lines[2].startswith("sensor/small (2, ") and lines[2].endswith(" MiB):")
    assert lines[3].split()[:4] == [new.name, "build", "ok", "dev"]  # the newest first
    assert lines[4].split()[:3] == [old.name, "build.json", "unreadable"]
    rows = json.loads(cli(capfd, "--json", "archive", "list")[1])
    assert [(r["role"], r["variant"], r["id"]) for r in rows] == [
        ("no-role", "no-variant", broken.name), ("sensor", "small", new.name), ("sensor", "small", old.name)]
    assert rows[1]["command"] == "build" and rows[1]["result"] == "ok" and rows[1]["path"] == str(new)
    assert rows[1]["size"] == sum(p.stat().st_size for p in new.rglob("*") if p.is_file())
    assert rows[1]["tag"] == "dev"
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
    with pytest.raises(UsageError, match="no build nope in current; see: familiar archive list"):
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
        with pytest.raises(UsageError, match="in current; see: familiar archive list"):
            choose(ctx, ident, "install")
    entry = json.loads((small / "build.json").read_text())["flash"][0]
    _edit_record(small, flash=[dict(entry, name="../../../../../../familiar.toml")])  # a build.json changed by hand
    with pytest.raises(UsageError, match=rf"build {small.name} has no image.bin \(its files: image.bin\)"):
        choose(ctx, small.name, "install")
    _edit_record(small, flash=[])
    with pytest.raises(UsageError, match=rf"build {small.name} has no image.bin \(its files: image.bin\)"):
        choose(ctx, small.name, "install")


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
