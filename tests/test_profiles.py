# SPDX-License-Identifier: Apache-2.0
import stat

import pytest

from familiar.common.errors import ConfigError, UsageError
from familiar.config import profiles


@pytest.mark.parametrize("name", ["lab", "Imp-Lab_2", "default"])
def test_safe_names_are_accepted(name):
    profiles.check_name(name)


@pytest.mark.parametrize("name", ["", "a b", "../x", "a/b", "ł", "a.b", "-~"])
def test_other_names_are_refused(name):
    with pytest.raises(UsageError, match="letters, digits, - and _"):
        profiles.check_name(name)


def test_default_is_made_once_and_readable_only_by_the_user():
    profiles.ensure_default()
    profiles.ensure_default()
    assert profiles.names() == ["default"]
    assert stat.S_IMODE(profiles.path_of("default").stat().st_mode) == 0o600
    assert stat.S_IMODE(profiles.folder().stat().st_mode) == 0o700
    assert profiles.load("default") == {"familiar": {"format": "v1"}}


def test_create_stores_absolute_paths(home):
    (home / "proj").mkdir()
    (home / "proj" / "lab.toml").write_text('[familiar]\nformat = "v1"\n')
    profiles.create("lab", home / "proj", home / "proj" / "lab.toml")
    assert profiles.load("lab")["profile"] == {"project": str(home / "proj"), "config": str(home / "proj" / "lab.toml")}


def test_create_refuses_an_existing_name_a_missing_folder_and_a_bad_config(home):
    profiles.create("lab")
    with pytest.raises(UsageError, match="already exists"):
        profiles.create("lab")
    with pytest.raises(UsageError, match="no such folder"):
        profiles.create("x", home / "none")
    (home / "pyproject.toml").write_text('[project]\nname = "x"\n')
    with pytest.raises(ConfigError, match="not a familiar configuration"):
        profiles.create("y", config_file=home / "pyproject.toml")
    assert profiles.names() == ["lab"]


def test_selection_order(home):
    (home / "proj" / "sub").mkdir(parents=True)
    profiles.ensure_default()
    for name in ("a", "b", "fallback"):
        profiles.create(name)
    profiles.create("proj", home / "proj")
    cwd = home / "proj" / "sub"
    user = {"familiar": {"format": "v1", "default_profile": "fallback"}}
    env = {"FAMILIAR_PROFILE": "b"}
    assert profiles.select("a", env, cwd, user) == ("a", "--profile")
    assert profiles.select(None, env, cwd, user) == ("b", "FAMILIAR_PROFILE")
    assert profiles.select(None, {}, cwd, user) == ("proj", "project folder")
    assert profiles.select(None, {}, home, user) == ("fallback", "default_profile")
    assert profiles.select(None, {}, home, {}) == ("default", "default")


def test_the_deepest_project_folder_wins(home):
    (home / "outer" / "inner" / "x").mkdir(parents=True)
    profiles.create("outer", home / "outer")
    profiles.create("inner", home / "outer" / "inner")
    assert profiles.select(None, {}, home / "outer" / "inner" / "x", {})[0] == "inner"
    assert profiles.select(None, {}, home / "outer", {})[0] == "outer"


def test_a_named_profile_must_exist(home):
    with pytest.raises(UsageError, match="no profile 'nope' \\(--profile\\)"):
        profiles.select("nope", {}, home, {})
    with pytest.raises(UsageError, match="FAMILIAR_PROFILE"):
        profiles.select(None, {"FAMILIAR_PROFILE": "nope"}, home, {})
    with pytest.raises(UsageError, match="invalid profile name"):
        profiles.select("../etc", {}, home, {})


def test_a_path_of_a_profile_is_set_and_taken_away_and_its_roles_stay(home):
    profiles.ensure_default()
    profiles.set_role("default", "desk", "nexus")
    profiles.set_path("default", "scripts", "/opt/scripts")
    data = profiles.load("default")
    assert data["paths"] == {"scripts": "/opt/scripts"} and data["roles"] == {"desk": "nexus"}
    profiles.set_path("default", "scripts", None)
    data = profiles.load("default")
    assert "paths" not in data and data["roles"] == {"desk": "nexus"}


def test_extra_roles_are_written_read_and_follow_a_rename_and_a_remove(home):
    profiles.ensure_default()
    profiles.set_role("default", "desk", "node")
    profiles.set_extra_roles("default", "desk", ["nexus", "probe"])
    assert profiles.extra_roles("default") == {"desk": ["nexus", "probe"]}
    assert '[extra_roles]\ndesk = ["nexus", "probe"]' in profiles.path_of("default").read_text()
    profiles.rename_board("desk", "hub")
    assert profiles.roles("default") == {"hub": "node"}
    assert profiles.extra_roles("default") == {"hub": ["nexus", "probe"]}
    profiles.set_extra_roles("default", "hub", [])
    assert profiles.extra_roles("default") == {} and "extra_roles" not in profiles.load("default")
    profiles.set_extra_roles("default", "hub", ["nexus"])
    profiles.forget_board("hub")
    assert profiles.roles("default") == {} and profiles.extra_roles("default") == {}


TWICE = "an extra role is never the role of the board, nor twice"


@pytest.mark.parametrize("tables, problem", [
    ('[roles]\ndesk = "node"\n[extra_roles]\ndesk = "nexus"\n', r'board = \["role", \.\.\.\]'),
    ('[roles]\ndesk = "node"\n[extra_roles]\ndesk = ["a b"]\n', r'board = \["role", \.\.\.\]'),
    ('[extra_roles]\ndesk = ["nexus"]\n', "the board has no role in \\[roles\\]"),
    ('[roles]\ndesk = "node"\n[extra_roles]\ndesk = ["node"]\n', TWICE),
    ('[roles]\ndesk = "node"\n[extra_roles]\ndesk = ["nexus", "nexus"]\n', TWICE),
])
def test_extra_roles_in_a_profile_are_checked(home, tables, problem):
    profiles.ensure_default()
    profiles.path_of("default").write_text('[familiar]\nformat = "v1"\n' + tables)
    with pytest.raises(ConfigError, match=r"\[extra_roles\] desk: " + problem):
        profiles.load("default")


def test_defined_roles_keep_their_order_and_what_they_mean(home):
    profiles.ensure_default()
    profiles.set_defined_role("default", "node", "")
    profiles.set_defined_role("default", "hub", "the hub")
    assert profiles.defined_roles("default") == {"node": "", "hub": "the hub"}
    assert '[defined_roles]\nnode = ""\nhub = "the hub"' in profiles.path_of("default").read_text()
    profiles.set_defined_role("default", "node", None)
    assert profiles.defined_roles("default") == {"hub": "the hub"}


def test_defined_roles_in_a_profile_are_checked(home):
    profiles.ensure_default()
    profiles.path_of("default").write_text('[familiar]\nformat = "v1"\n[defined_roles]\nhub = 3\n')
    with pytest.raises(ConfigError, match=r"\[defined_roles\]: role = \"what it means\""):
        profiles.load("default")

