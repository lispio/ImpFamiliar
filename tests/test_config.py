# SPDX-License-Identifier: Apache-2.0
import tomllib

import pytest

from familiar.config import reading, schema, writing
from familiar.common.errors import ConfigError, UsageError

GOOD_USER = """\
[familiar]
format = "v1"
default_profile = "lab"

[log]
max_kib = 64
backups = 2
"""


def error_of(text, kind="user"):
    with pytest.raises(ConfigError) as e:
        reading.parse(text, "f.toml", kind)
    return str(e.value)


def test_the_line_of_an_entry_is_the_line_of_its_table():
    text = ('[[commands]]\nname = "build"\n\n[[commands]]\n# a comment\nname = \'flash\'  # inline\n\n'
            '[commands.other]\nname = "inline"\n\n[[pipelines]]\nname = "nightly"\n')
    assert reading.entry_line(text, "commands", "build") == 1
    assert reading.entry_line(text, "commands", "flash") == 4  # its [[commands]], not the line of its name
    assert reading.entry_line(text, "commands", "inline") is None  # not a [[commands]]
    assert reading.entry_line(text, "commands", "nightly") is None  # of another table
    assert reading.entry_line(text, "pipelines", "nightly") == 11


def test_valid_file_is_read():
    data = reading.parse(GOOD_USER, "f.toml", "user")
    assert data["log"] == {"max_kib": 64, "backups": 2}


def test_file_without_familiar_table_is_refused():
    # e.g. pyproject.toml pointed at by mistake
    assert "not a familiar configuration" in error_of('[project]\nname = "x"\n', "project")


def test_familiar_table_without_format_is_refused():
    assert "not a familiar configuration" in error_of("[familiar]\n")


def test_newer_format_is_refused():
    message = error_of('[familiar]\nformat = "v2"\n')
    assert "newer than this familiar knows" in message and "update familiar" in message


@pytest.mark.parametrize("value", ["1", '"1"', '"v0"', '"v1.1"', '"V1"', "true"])
def test_format_must_be_v_and_a_whole_number_from_1(value):
    assert error_of(f"[familiar]\nformat = {value}\n").startswith("f.toml:2: format must be v1, v2, ...")


def test_toml_syntax_error_has_the_line():
    message = error_of('[familiar]\nformat = "v1"\nbroken =\n')
    assert "invalid TOML" in message and "line 3" in message


def test_unknown_table_is_reported_with_its_line_and_the_allowed_ones():
    message = error_of('[familiar]\nformat = "v1"\n\n[logs]\nmax_kib = 1\n')
    assert message == "f.toml:4: unknown table [logs] (allowed: archive, familiar, history, log, monitor, save, tui)"


def test_unknown_key_is_reported_with_its_line_and_the_allowed_ones():
    message = error_of('[familiar]\nformat = "v1"\n[log]\nmax_kb = 64\n')
    assert message == "f.toml:4: unknown key 'max_kb' in [log] (allowed: backups, max_kib)"


def test_wrong_type_is_reported_with_its_line():
    assert error_of('[familiar]\nformat = "v1"\n[log]\nbackups = "2"\n') == (
        "f.toml:4: log.backups must be a whole number")
    assert error_of('[familiar]\nformat = "v1"\n[log]\nbackups = true\n') == (
        "f.toml:4: log.backups must be a whole number")


def test_project_file_has_its_own_schema():
    assert "unknown table [log]" in error_of('[familiar]\nformat = "v1"\n[log]\nbackups = 1\n', "project")


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="no such file"):
        reading.load(tmp_path / "none.toml", "project")


def test_project_file_is_found_here_or_above(tmp_path):
    (tmp_path / "repo" / "a" / "b").mkdir(parents=True)
    (tmp_path / "repo" / schema.PROJECT_FILE).write_text('[familiar]\nformat = "v1"\n')
    assert reading.find_project_file(tmp_path / "repo" / "a" / "b") == tmp_path / "repo" / schema.PROJECT_FILE
    assert reading.find_project_file(tmp_path) is None


# --- changing one value ----------------------------------------------------------------------------------------------

MINE = """\
# my settings
[familiar]
format = "v1"  # do not touch

[save]
warn_after = "2d"
  folder = '/old'   # the big disk

[log]
backups = 2
"""


def changed(tmp_path, text, value, table="save"):
    path = tmp_path / "config.toml"
    path.write_text(text)
    writing.set_value(path, "user", table, "folder", value)
    return path.read_text()


def test_a_value_is_changed_in_its_line_and_the_rest_of_the_file_stays(tmp_path):
    assert changed(tmp_path, MINE, "/new") == MINE.replace("'/old'", '"/new"')


def test_a_value_is_added_to_its_table_or_with_a_new_table(tmp_path):
    without = MINE.replace("  folder = '/old'   # the big disk\n", "")
    assert changed(tmp_path, without, "/new") == without.replace("[save]\n", '[save]\nfolder = "/new"\n')
    assert changed(tmp_path, MINE.rstrip("\n"), "/h", "history") == MINE + '\n[history]\nfolder = "/h"\n'


def test_a_value_is_taken_away(tmp_path):
    assert changed(tmp_path, MINE, None) == MINE.replace("  folder = '/old'   # the big disk\n", "")
    assert changed(tmp_path, MINE, None, "history") == MINE  # it was not there


def test_without_a_file_a_value_makes_one(tmp_path):
    path = tmp_path / "config.toml"
    writing.set_value(path, "user", "save", "folder", None)
    assert not path.exists()
    writing.set_value(path, "user", "save", "folder", "/new")
    assert reading.load(path, "user") == {"familiar": {"format": "v1"}, "save": {"folder": "/new"}}


@pytest.mark.parametrize("save", ['save = { folder = "/old" }\n[familiar]\nformat = "v1"\n',
                                  '[familiar]\nformat = "v1"\n[save]\nfolder = """\n/old"""\n'])
def test_a_file_written_in_an_unusual_way_is_left_as_it_is(tmp_path, save):
    with pytest.raises(ConfigError, match=r'write folder = "/new" in \[save\] yourself'):
        changed(tmp_path, save, "/new")
    assert (tmp_path / "config.toml").read_text() == save


@pytest.mark.parametrize("value", ['zażółć "x" \\ \'', "imp \N{IMP}", "a\x7fb", ["one", "\N{IMP}"]])
def test_a_string_written_to_a_file_is_read_back_the_same(value):
    assert tomllib.loads(f"x = {writing.toml_string(value)}") == {"x": value}


# --- one entry changed or taken away ---------------------------------------------------------------------------------

ENTRIES = """\
[familiar]
format = "v1"

[[commands]]
name = "one"   # the first
# what runs
run = ["echo",
       "one"]

# the second one
[[commands]]
name = "two"
help = "old"   # to change
run = ["true"]"""


def change(name, values, check=lambda entries: None, text=ENTRIES):
    return writing.changed_entry("familiar.toml", text, "project", "commands", name, values, check)


def test_one_entry_changes_in_its_own_lines_and_the_rest_stays():
    found = change("two", {"help": None, "group": "g", "run": ["true"]})  # run as it is: its line stays
    assert found["text"] == ENTRIES.replace('help = "old"   # to change\n', 'group = "g"\n')  # no new line at the end
    assert found["diff"] == [' name = "two"', '-help = "old"   # to change', '+group = "g"', ' run = ["true"]']
    assert found["comments"] == ['help = "old"   # to change']


def test_a_value_in_several_lines_is_one_key_and_the_comment_before_it_stays():
    found = change("one", {"run": ["echo", "hi"]})
    assert found["text"] == ENTRIES.replace('run = ["echo",\n       "one"]', 'run = ["echo", "hi"]')
    assert found["comments"] == []


def test_a_change_the_check_refuses_or_that_changes_nothing_is_not_written():
    def refuse(entries):
        raise ConfigError("command 'two': no")

    with pytest.raises(UsageError, match="command 'two': no; nothing was written"):
        change("two", {"help": "new"}, refuse)
    with pytest.raises(UsageError, match="'two' is like that already"):
        change("two", {"help": "old", "group": None})


def test_an_entry_is_taken_away_with_the_empty_line_before_it():
    found = writing.removed_entry("familiar.toml", ENTRIES, "project", "commands", "one")
    assert found["text"] == ENTRIES.replace('\n[[commands]]\nname = "one"   # the first\n# what runs\nrun = ["echo",\n'
                                            '       "one"]\n', "")
    assert found["comments"] == ['name = "one"   # the first', "# what runs"]


def test_an_entry_written_inline_is_neither_changed_nor_taken_away():
    text = 'commands = [{ name = "one", run = ["true"] }]\n[familiar]\nformat = "v1"\n'
    with pytest.raises(ConfigError, match="written in a way familiar does not change"):
        change("one", {"help": "x"}, text=text)
    with pytest.raises(ConfigError, match="written in a way familiar does not change"):
        writing.removed_entry("familiar.toml", text, "project", "commands", "one")
