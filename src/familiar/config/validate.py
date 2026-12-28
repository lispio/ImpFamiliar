# SPDX-License-Identifier: Apache-2.0
"""The checks of the lists in a file ([[commands]], [[types]], ...), for the modules that read them: an error names the
file and the entry."""

from ..common.errors import ConfigError
from .schema import NAME


def fail(path, where, message):
    """An error in the file path; where: the entry or the table it is in, e.g. "command 'build'"."""
    raise ConfigError(f"{path}: {where}: {message}")


def entries(path, table, data):
    """The entries of a list of tables, [[table]] in the file."""
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        fail(path, table, f"must be a list of entries: [[{table}]]")
    return data


def named(path, table, data, what):
    """(name, where, entry) for each entry of [[table]]: every one has a name, and no two the same. where: the entry
    for the errors, e.g. "command 'build'" for what = "command"."""
    names = set()
    for number, entry in enumerate(entries(path, table, data), 1):
        name = entry.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name):
            fail(path, f"{table} entry {number}", "name is required: letters, digits, - and _")
        where = f"{what} '{name}'"
        if name in names:
            fail(path, where, "this name is used twice")
        names.add(name)
        yield name, where, entry


def known(path, where, entry, allowed):
    """Every key of the entry is one of allowed: a typing error is told, not left out in silence."""
    for key in entry:
        if key not in allowed:
            fail(path, where, f"unknown key '{key}' (allowed: {', '.join(sorted(allowed))})")
