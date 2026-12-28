# SPDX-License-Identifier: Apache-2.0
"""familiar script list / run: the scripts of a project, from the path scripts."""

import json
import re
import stat

import pytest

from familiar.actions import act_script
from familiar.cli.main import main
from familiar.common import log, paths
from familiar.common.errors import EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_STOPPED, EXIT_USAGE

LAB = """\
[familiar]
format = "v1"

[paths]
scripts = "{project}/scripts"
"""


@pytest.fixture
def scripts(home):
    """The folder of the scripts: two of them, and files that are none (hidden, a cache, compiled)."""
    (home / "work" / "familiar.toml").write_text(LAB)
    folder = home / "work" / "scripts"
    folder.mkdir()
    (folder / "hello.sh").write_text("#!/bin/bash\n# SPDX-License-Identifier: GPL-3.0-or-later\n"
                                     "# Say hello and the arguments.\necho hello \"$@\"\n")
    (folder / "count.py").write_text('#!/usr/bin/env python3\n"""Count the arguments.\n\nMore.\n"""\n'
                                     "import sys\nprint(len(sys.argv) - 1)\n")
    (folder / ".hidden.sh").write_text("echo hidden\n")
    (folder / "__pycache__").mkdir()
    (folder / "count.cpython-311.pyc").write_bytes(b"")
    return folder


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def test_list_shows_the_names_and_what_they_do(capfd, scripts):
    code, out, err = cli(capfd, "script", "list")
    assert code == EXIT_OK and out.splitlines() == ["count.py  Count the arguments.",
                                                    "hello.sh  Say hello and the arguments."]
    rows = json.loads(cli(capfd, "--json", "script", "list")[1])
    assert [r["name"] for r in rows] == ["count.py", "hello.sh"]


def test_a_script_without_a_description(capfd, scripts):
    (scripts / "bare.sh").write_text("echo bare\n")
    assert "bare.sh\n" in cli(capfd, "script", "list")[1]


def test_run_by_the_whole_name_or_without_the_suffix(capfd, scripts):
    code, out, err = cli(capfd, "script", "run", "hello.sh", "--", "a b", "c")
    assert code == EXIT_OK and out == "hello a b c\n"
    assert cli(capfd, "script", "run", "count", "--", "1", "2", "3")[1] == "3\n"  # .py without x: python
    assert "script: count.py (3 arguments)" in log.path_of("default").read_text()


def test_a_script_runs_in_the_workdir(capfd, scripts, home):
    (scripts / "where.sh").write_text("pwd\n")
    assert cli(capfd, "script", "run", "where")[1] == f"{home / 'work'}\n"


def test_names_that_are_not_one_script(capfd, scripts):
    (scripts / "count.sh").write_text("echo sh\n")
    assert "several scripts are named 'count': count.py, count.sh" in cli(capfd, "script", "run", "count")[2]
    assert "no script 'nope'" in cli(capfd, "script", "run", "nope")[2]
    code, out, err = cli(capfd, "script", "run", "../work/scripts/hello.sh")
    assert code == EXIT_USAGE and "give the name of a script in" in err


def test_a_script_that_cannot_be_run(capfd, scripts):
    (scripts / "notes.txt").write_text("text\n")
    code, out, err = cli(capfd, "script", "run", "notes.txt")
    assert code == EXIT_USAGE and "notes.txt is not executable: chmod +x it, or name it .py or .sh" in err
    (scripts / "notes.txt").chmod(0o755)
    (scripts / "notes.txt").write_text("#!/bin/sh\necho run\n")
    assert cli(capfd, "script", "run", "notes.txt")[1] == "run\n"


def test_dry_run_failure_save_and_duration(capfd, scripts, home):
    (scripts / "fail.sh").write_text("exit 5\n")
    (scripts / "slow.sh").write_text("sleep 10\n")
    code, out, err = cli(capfd, "script", "run", "hello", "--dry-run", "--", "x")
    assert code == EXIT_OK and out == f"in {home / 'work'}:\n  bash {scripts / 'hello.sh'} x\n"
    code, out, err = cli(capfd, "script", "run", "fail")
    assert code == EXIT_FAILED and "fail.sh: failed with exit code 5" in err
    assert cli(capfd, "script", "run", "slow", "--duration", "1s")[0] == EXIT_STOPPED
    assert cli(capfd, "script", "run", "hello", "--save")[0] == EXIT_OK
    [saved] = (paths.data_dir() / "default").iterdir()
    assert re.fullmatch(r"script-hello-.*\.log", saved.name) and saved.read_text().endswith(" hello\n")


def test_without_a_scripts_folder(capfd, home):
    code, out, err = cli(capfd, "script", "list")
    assert code == EXIT_CONFIG and "no scripts folder" in err
    (home / "work" / "familiar.toml").write_text(LAB)
    code, out, err = cli(capfd, "script", "list")
    assert code == EXIT_CONFIG and "is not a folder" in err


def test_another_folder_from_the_command_line_also_without_a_project(capfd, home):
    (home / "mine").mkdir()
    (home / "mine" / "own.sh").write_text("# My own script.\necho own\n")
    assert cli(capfd, "--path", "scripts=../mine", "script", "list")[1] == "own.sh  My own script.\n"
    assert cli(capfd, "--path", "scripts=../mine", "script", "run", "own")[1] == "own\n"


@pytest.fixture
def two(scripts, home):
    """A second folder of scripts (scripts_sd), with one name that both have."""
    (home / "work" / "familiar.toml").write_text(LAB + 'scripts_sd = "{project}/sd-tools"\n')
    folder = home / "work" / "sd-tools"
    folder.mkdir()
    (folder / "hello.sh").write_text("# Say hello from the card.\necho card\n")
    (folder / "check.sh").write_text("# Check the card.\necho checked\n")
    return folder


def test_several_folders_are_listed_each_under_its_name(capfd, two):
    assert cli(capfd, "script", "list")[1].splitlines() == [
        "scripts:", "  count.py  Count the arguments.", "  hello.sh  Say hello and the arguments.",
        "sd-tools:", "  check.sh  Check the card.", "  hello.sh  Say hello from the card."]
    rows = json.loads(cli(capfd, "--json", "script", "list")[1])
    assert rows[2] == {"name": "check.sh", "help": "Check the card.", "folder": "sd-tools",
                       "path": str(two / "check.sh")}


def test_a_name_in_two_folders_needs_the_folder_too(capfd, two):
    assert cli(capfd, "script", "run", "check")[1] == "checked\n"  # only one folder has it
    code, out, err = cli(capfd, "script", "run", "hello")
    assert code == EXIT_USAGE
    assert "several scripts are named 'hello': scripts/hello.sh, sd-tools/hello.sh; give the whole name" in err
    assert cli(capfd, "script", "run", "sd-tools/hello")[1] == "card\n"
    assert cli(capfd, "script", "run", "scripts_sd/hello.sh")[1] == "card\n"  # the name of the path too
    assert cli(capfd, "script", "run", "scripts/hello")[1] == "hello\n"
    assert cli(capfd, "script", "run", "nowhere/hello")[0] == EXIT_USAGE


def test_folders_of_the_same_name_show_the_one_above_and_the_same_folder_is_there_once(capfd, scripts, home):
    (home / "sd" / "scripts").mkdir(parents=True)
    (home / "sd" / "scripts" / "check.sh").write_text("# Check the card.\necho checked\n")
    (home / "work" / "familiar.toml").write_text(
        LAB + f'scripts_again = "{{project}}/scripts"\nscripts_sd = "{home}/sd/scripts"\n')
    lines = cli(capfd, "script", "list")[1].splitlines()
    assert [line for line in lines if not line.startswith(" ")] == ["work/scripts:", "sd/scripts:"]
    assert cli(capfd, "script", "run", "sd/scripts/check")[1] == "checked\n"


def test_a_missing_folder_is_told_and_the_others_work(capfd, scripts, home):
    (home / "work" / "familiar.toml").write_text(LAB + 'scripts_sd = "{project}/sd-tools"\n')
    code, out, err = cli(capfd, "script", "list")
    assert code == EXIT_OK and "hello.sh" in out
    assert f"warning: the scripts folder {home / 'work' / 'sd-tools'} (scripts_sd) is not a folder" in err
    assert cli(capfd, "script", "run", "hello")[1] == "hello\n"


def test_the_scripts_run_last_are_kept_the_newest_first_and_a_broken_file_does_not_matter(
        capfd, scripts, home, open_ctx):
    for name in ("hello", "count", "hello"):
        assert cli(capfd, "script", "run", name)[0] == EXIT_OK
    cli(capfd, "script", "run", "count", "--dry-run")  # nothing ran
    assert act_script.recent(open_ctx()) == [str(scripts / "hello.sh"), str(scripts / "count.py")]
    kept = paths.state_dir() / "recent-scripts-default.json"
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600
    for broken in ("{", "[]", '{"scripts": 1}'):
        kept.write_text(broken)
        assert act_script.recent(open_ctx()) == []
    assert cli(capfd, "script", "run", "hello")[0] == EXIT_OK
    assert act_script.recent(open_ctx()) == [str(scripts / "hello.sh")]


@pytest.mark.parametrize("text, about", [
    ("#!/bin/sh\n# SPDX-License-Identifier: MIT\n#\n# Check the card.\n#\n# Options:\n#   -v  say more\n\n# not this\n",
     "Check the card.\n\nOptions:\n  -v  say more"),
    ("# One line.\necho x\n# not this\n", "One line."),
    ('#!/usr/bin/env python3\n"""Count.\n\n    Usage:\n      count A B\n    """\nimport sys\n',
     "Count.\n\nUsage:\n  count A B"),
    ('"""One line."""\n', "One line."),
    ("#!/bin/sh\necho x\n# not this\n", ""),
    ("", ""),
])
def test_about_is_the_whole_description_at_the_start(tmp_path, text, about):
    path = tmp_path / "script"
    path.write_text(text)
    assert act_script.about(path) == about
    assert act_script.describe(path) == about.split("\n")[0]
