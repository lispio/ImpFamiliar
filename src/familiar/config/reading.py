# SPDX-License-Identifier: Apache-2.0
"""Reading a configuration file and checking it against its schema; the line of a table or key, for the errors."""

import re
import tomllib
from pathlib import Path

from ..common.errors import ConfigError
from .schema import ELSEWHERE, FORMAT, FORMAT_TEXT, PROJECT_FILE, SCHEMAS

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


def entry_line(text, table, name):
    """The line number of the [[table]] whose name = "name" (e.g. a command); None if not found."""
    header = None
    for number, line in enumerate(text.splitlines(), 1):
        m = _TABLE.match(line)
        if m:
            header = number if m[1] == table and line.lstrip().startswith("[[") else None
            continue
        if header is not None and re.match(r"^\s*name\s*=", line):
            try:
                if tomllib.loads(line.strip()).get("name") == name:
                    return header
            except tomllib.TOMLDecodeError:
                pass
            header = None  # its name is another one
    return None


def table_of(line):
    """The table a line opens ([table] or [[table]]), or None for any other line."""
    m = _TABLE.match(line)
    return m[1] if m else None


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
            hint = ELSEWHERE.get((kind, table), f"allowed: {', '.join(sorted(schema))}")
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


def find_project_file(start):
    """The nearest familiar.toml in start or in a folder above it (like git looks for .git); None if none."""
    start = Path(start).resolve()
    for folder in (start, *start.parents):
        candidate = folder / PROJECT_FILE
        if candidate.is_file():
            return candidate
    return None
