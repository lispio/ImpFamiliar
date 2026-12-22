# SPDX-License-Identifier: Apache-2.0
"""Configuration files: the user's, the profiles' and the project's.

Every file is TOML and starts with

    [familiar]
    format = "v1"

A file without it is refused, so another TOML file (e.g. pyproject.toml) is never taken for a configuration.
The format is one number: v1, v2, ... A new number is an incompatible change. A format newer than this familiar
knows is refused: the file is left as it is, familiar has to be updated.
Unknown tables and keys are errors, reported with the file and, where it can be found, the line.

    user     ~/.config/familiar/config.toml            general settings (optional)
    profile  ~/.config/familiar/profiles/<name>.toml   one profile (familiar.config.profiles)
    project  any name, by default familiar.toml        what a project defines (familiar.project)
    pipelines  the file pipelines in [project] names   the pipelines of a project (familiar.project.pipeline)
    board-types  ~/.config/familiar/board-types.toml   the user's board types (familiar.boards)
    boards   ~/.config/familiar/boards.toml            the collection of boards (familiar.boards)
"""

import json
import re
import tomllib
from pathlib import Path

from ..common import paths
from ..common.errors import ConfigError, UsageError

FORMAT = 1
FORMAT_TEXT = f"v{FORMAT}"
PROJECT_FILE = "familiar.toml"
NAME = re.compile(r"[A-Za-z0-9_-]+")  # of a profile, a board, a role, a command, ...

# The tables and keys each kind of file may have, with the type of every value.
SCHEMAS = {
    "user": {
        "familiar": {"format": str, "default_profile": str, "mode": str},
        "log": {"max_kib": int, "backups": int},
        "save": {"warn_after": str, "folder": str},
        "history": {"folder": str},
        "monitor": {"reconnect": str},
        "tui": {"boards_refresh": str},
    },
    "profile": {
        "familiar": {"format": str},
        "profile": {"project": str, "config": str},
        "paths": None,  # checked by familiar.config.profiles and familiar.project
        "roles": None,  # checked by familiar.config.profiles
        "extra_roles": None,  # checked by familiar.config.profiles
        "defined_roles": None,  # checked by familiar.config.profiles
    },
    # Only the tables here; what is in them is checked by familiar.project, familiar.boards and familiar.project.card.
    "project": {
        "familiar": {"format": str},
        "project": None,
        "paths": None,
        "variants": None,
        "commands": None,
        "types": None,
        "roles": None,
        "docs": None,
        "devices": None,
    },
    "pipelines": {
        "familiar": {"format": str},
        "project": {"name": str},
        "pipelines": None,  # checked by familiar.project.pipeline
    },
    "board-types": {
        "familiar": {"format": str},
        "types": None,
    },
    "boards": {
        "familiar": {"format": str},
        "boards": None,
    },
}

# A table in the wrong file: where it belongs.
_ELSEWHERE = {("project", "pipelines"): 'the pipelines are in a file of their own, named in [project]: '
                                        'pipelines = "pipelines.toml"'}

_TABLE = re.compile(r"^\s*\[\[?\s*([A-Za-z0-9_.-]+)\s*\]")
_FORMAT = re.compile(r"v([1-9][0-9]*)")


def find_line(text, table, key=None):
    """The line number of [table], or of key = ... inside it; None if not found (e.g. an inline table)."""
    current = None
    for number, line in enumerate(text.splitlines(), 1):
        m = _TABLE.match(line)
        if m:
            current = m[1]
            if key is None and current == table:
                return number
            continue
        if key is not None and current == table and re.match(rf"^\s*{re.escape(key)}\s*=", line):
            return number
    return None


def where(path, text, table, key=None):
    """The file for an error, with the line when it is found: "familiar.toml:12"."""
    line = find_line(text, table, key)
    return f"{path}:{line}" if line else str(path)


def _type_ok(value, expected):
    if expected is int:
        return type(value) is int  # bool is an int in Python, but not here
    return isinstance(value, expected)


def parse(text, path, kind):
    """The data of one configuration file of the given kind; ConfigError if it is not valid."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: invalid TOML: {e}") from None
    head = data.get("familiar")
    if not isinstance(head, dict) or "format" not in head:
        raise ConfigError(
            f'{path}: not a familiar configuration (no [familiar] table with format = "{FORMAT_TEXT}")')
    m = _FORMAT.fullmatch(head["format"]) if isinstance(head["format"], str) else None
    if not m:
        raise ConfigError(f'{where(path, text, "familiar", "format")}: format must be v1, v2, ... '
                          f'(e.g. format = "{FORMAT_TEXT}")')
    if int(m[1]) > FORMAT:
        raise ConfigError(
            f"{path}: format {head['format']} is newer than this familiar knows ({FORMAT_TEXT}); update familiar")
    schema = SCHEMAS[kind]
    for table, values in data.items():
        if table not in schema:
            hint = _ELSEWHERE.get((kind, table), f"allowed: {', '.join(sorted(schema))}")
            raise ConfigError(f"{where(path, text, table)}: unknown table [{table}] ({hint})")
        if schema[table] is None:
            continue  # checked elsewhere
        if not isinstance(values, dict):
            raise ConfigError(f"{where(path, text, table)}: {table} must be a table")
        for key, value in values.items():
            if key not in schema[table]:
                allowed = ", ".join(sorted(schema[table]))
                raise ConfigError(
                    f"{where(path, text, table, key)}: unknown key '{key}' in [{table}] (allowed: {allowed})")
            expected = schema[table][key]
            if not _type_ok(value, expected):
                kind_name = {int: "a whole number", str: "a string"}[expected]
                raise ConfigError(f"{where(path, text, table, key)}: {table}.{key} must be {kind_name}")
    return data


def load(path, kind):
    """The data of the file path, checked as parse does; ConfigError also when it cannot be read."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError(f"{path}: no such file") from None
    except OSError as e:
        raise ConfigError(f"{path}: cannot be read ({e.strerror})") from None
    return parse(text, path, kind)


# --- writing ---------------------------------------------------------------------------------------------------------

def toml_string(value):
    """A string, or a list of them, as it is written in a TOML file: JSON, with the characters as they are (JSON
    writes some, like emoji, as two codes, which TOML refuses), but DEL as its code."""
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def toml_value(value, indent=""):
    """A value of an entry as it is written in the file; the tables of a list (the steps of a pipeline) each in a line
    of its own."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{key} = {toml_value(v, indent)}" for key, v in value.items()) + " }"
    if isinstance(value, list) and any(isinstance(v, dict) for v in value):
        return "[\n" + "".join(f"{indent}    {toml_value(v, indent + '    ')},\n" for v in value) + f"{indent}]"
    return toml_string(value)


def _changed(text, table, key, value):
    """text with key = value in [table], or without the key (value None): only its line is changed, added or taken
    away. It may be wrong for a file written in an unusual way: see set_value."""
    lines = text.splitlines(keepends=True)
    number = find_line(text, table, key)
    if number:
        m = re.fullmatch(r"""(\s*\w+\s*=\s*)("(?:[^"\\]|\\.)*"|'[^']*')(.*)""", lines[number - 1], re.DOTALL)
        if value is None:
            del lines[number - 1]
        elif m:
            lines[number - 1] = m[1] + toml_string(value) + m[3]  # m[3]: a comment after the value stays
    elif value is not None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        header = find_line(text, table)
        if header:
            lines.insert(header, f"{key} = {toml_string(value)}\n")
        else:
            lines += ["\n", f"[{table}]\n", f"{key} = {toml_string(value)}\n"]
    return "".join(lines)


def set_value(path, kind, table, key, value):
    """Set a string in a file the user writes (value None: take the key away). All the rest of the file stays, the
    comments too: one line changes. When the result would not say exactly that, nothing is written: ConfigError."""
    path = Path(path)
    try:
        text = path.read_bytes().decode() if path.exists() else f'[familiar]\nformat = "{FORMAT_TEXT}"\n'
        wanted = parse(text, path, kind)
        values = dict(wanted.get(table, {}))
        if values.get(key) == value:
            return
        values.pop(key, None)
        new = _changed(text, table, key, value)
        wanted[table] = values if value is None else values | {key: value}
        try:
            same = tomllib.loads(new) == wanted
        except tomllib.TOMLDecodeError:
            same = False
        if not same:
            line = "take the key away" if value is None else f"write {key} = {toml_string(value)}"
            raise ConfigError(f"{where(path, text, table, key)}: written in a way familiar does not change; nothing "
                              f"was changed, {line} in [{table}] yourself")
        paths.write_private(path, new)
    except OSError as e:
        raise ConfigError(f"{path}: cannot be changed ({e.strerror})") from None


def new_entry(path, text, kind, table, entry, check):
    """The text to put at the end of text, the file path of this kind, for one more entry of [[table]]; check(entries):
    reads them all, as when the file is read. What is there stays as it is: only the end is new."""
    data = parse(text, path, kind)
    data[table] = [*entries(path, table, data.get(table, [])), entry]
    try:
        check(data[table])
    except ConfigError as e:
        raise UsageError(f"{e}; nothing was written") from None
    new = ("" if not text or text.endswith("\n") else "\n") + f"\n[[{table}]]\n" + "".join(
        f"{key} = {toml_value(value)}\n" for key, value in entry.items())
    try:
        same = tomllib.loads(text + new) == data
    except tomllib.TOMLDecodeError:  # e.g. commands = [...] in place of [[commands]]
        same = False
    if not same:
        raise ConfigError(f"{path}: written in a way familiar does not change; nothing was written, add this yourself:"
                          f"\n{new}")
    return new


# --- the checks of the lists in a file ([[commands]], [[types]], ...), for the modules that read them ---------------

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


def find_project_file(start):
    """The nearest familiar.toml in start or in a folder above it (like git looks for .git); None if none."""
    start = Path(start).resolve()
    for folder in (start, *start.parents):
        candidate = folder / PROJECT_FILE
        if candidate.is_file():
            return candidate
    return None
