# SPDX-License-Identifier: Apache-2.0
"""Writing to a configuration file the user writes too: one value changed, or one entry added at the end; the rest of
the file, its comments too, stays as it is."""

import json
import re
import tomllib
from pathlib import Path

from ..common import paths
from ..common.errors import ConfigError, UsageError
from .reading import find_line, parse, where
from .schema import FORMAT_TEXT
from .validate import entries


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
        m = re.fullmatch(r"""(\s*\w+\s*=\s*)("(?:[^"\\]|\\.)*"|'[^']*'|\[[^\]\n]*\])(.*)""", lines[number - 1],
                         re.DOTALL)  # a string, or a list in one line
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
    """Set a string, or a list of them, in a file the user writes (value None: take the key away). All the rest of the
    file stays, the comments too: one line changes. When the result would not say exactly that, nothing is written:
    ConfigError."""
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
