# SPDX-License-Identifier: Apache-2.0
"""Writing to a configuration file the user writes too: one value changed, or one entry added at the end; the rest of
the file, its comments too, stays as it is."""

import difflib
import json
import re
import tomllib
from pathlib import Path

from ..common import paths
from ..common.errors import ConfigError, UsageError
from .reading import entry_line, find_line, parse, table_of, where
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


# --- one entry changed or taken away (familiar command edit, pipeline remove, ...) ------------------------------------

def _has_comment(line):
    """Whether a line has a comment: a # outside a string."""
    quote, escaped = None, False
    for char in line:
        if quote:
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#":
            return True
    return False


def _is_comment(line):
    """An empty line, or one with only a comment."""
    return not line.strip() or line.lstrip().startswith("#")


def _span(text, table, name):
    """(the lines of text, (first, end)): the [[table]] entry named name is lines[first:end], from its header to its
    last line before the next table that is not empty or only a comment (those are of what comes next). (lines, None)
    when its header is not found, e.g. an entry written inline."""
    lines = text.splitlines(keepends=True)
    header = entry_line(text, table, name)
    if header is None:
        return lines, None
    end = header
    for number in range(header, len(lines)):
        if table_of(lines[number]):
            break
        if not _is_comment(lines[number]):
            end = number + 1
    return lines, (header - 1, end)


def _keys(lines):
    """[(key, lines)]: the keys of an entry in their order, each with its lines (a value may take several) and the
    comments before it; None for the comments after the last one. None when the lines are not read that way."""
    found, current = [], []
    for line in lines:
        current.append(line)
        try:
            data = tomllib.loads("".join(current))
        except tomllib.TOMLDecodeError:
            continue
        if data:  # the first line where it is whole: one key
            found.append((next(iter(data)), current))
            current = []
    if current:
        if not all(_is_comment(line) for line in current):
            return None
        found.append((None, current))
    return found


def _ended(lines):
    """The lines, each with its new line at its end (the last line of a file may have none)."""
    return [line if line.endswith("\n") else line + "\n" for line in lines]


def _diff(old, new):
    """The lines taken away (-) and put in (+), with one line around each change."""
    found = difflib.unified_diff([line.rstrip("\n") for line in old], [line.rstrip("\n") for line in new],
                                 lineterm="", n=1)
    return [line for line in found if not line.startswith(("---", "+++", "@@"))]


def _unusual(path, text, table, name):
    return ConfigError(f"{where(path, text, table)}: {table} '{name}' is written in a way familiar does not change; "
                       "nothing was changed: change it in the file yourself")


def _index(path, data, table, name):
    found = entries(path, table, data.get(table, []))
    index = next((i for i, entry in enumerate(found) if entry.get("name") == name), None)
    if index is None:
        raise UsageError(f"{path.name}: no {table} entry '{name}'")
    return found, index


def changed_entry(path, text, kind, table, name, values, check):
    """The [[table]] entry named name of text, the file path of this kind, with values: {key: its new value, or None
    to take it away}; a new key goes before run or steps, or at the end. The other keys stay in their lines, with their
    comments; check(entries) reads them all, as when the file is read. Returns {"text": the whole new text, "diff":
    the lines changed, "comments": those that go}. Nothing changed: UsageError."""
    path = Path(path)
    data = parse(text, path, kind)
    found, index = _index(path, data, table, name)
    values = {key: value for key, value in values.items() if found[index].get(key) != value}  # the same: its lines stay
    if not values:
        raise UsageError(f"'{name}' is like that already; nothing was written")
    entry = dict(found[index])
    for key, value in values.items():
        if value is None:
            entry.pop(key, None)
        else:
            entry[key] = value
    data[table] = [*found[:index], entry, *found[index + 1:]]
    try:
        check(data[table])
    except ConfigError as e:
        raise UsageError(f"{e}; nothing was written") from None
    lines, span = _span(text, table, name)
    keys = _keys(lines[span[0] + 1:span[1]]) if span else None
    if keys is None:
        raise _unusual(path, text, table, name)
    out, comments = [lines[span[0]]], []
    new = [key for key, value in values.items() if value is not None and key not in found[index]]
    for key, chunk in keys:
        if key in ("run", "steps") and new:
            out += [f"{k} = {toml_value(values[k])}\n" for k in new]
            new = []
        if key not in values:
            out += chunk
            continue
        lead = next((i for i, line in enumerate(chunk) if not _is_comment(line)), len(chunk))
        comments += [line.strip() for line in chunk[lead:] if _has_comment(line)]
        out += chunk[:lead] + ([f"{key} = {toml_value(values[key])}\n"] if values[key] is not None else [])
    if new:
        at = len(out) - (len(keys[-1][1]) if keys[-1][0] is None else 0)
        out[at:at] = [f"{k} = {toml_value(values[k])}\n" for k in new]
    out = _ended(out)
    if span[1] == len(lines) and not lines[-1].endswith("\n"):  # the end of a file without a new line: so it stays
        out[-1] = out[-1].removesuffix("\n")
    result = "".join(lines[:span[0]] + out + lines[span[1]:])
    _same(path, text, table, name, result, data)
    return {"text": result, "diff": _diff(lines[span[0]:span[1]], out), "comments": comments}


def removed_entry(path, text, kind, table, name):
    """text without the [[table]] entry named name (and the empty line before it): {"text", "diff", "comments"} as
    changed_entry gives them. Whether other entries name it is for the caller to say."""
    path = Path(path)
    data = parse(text, path, kind)
    found, index = _index(path, data, table, name)
    lines, span = _span(text, table, name)
    if span is None:
        raise _unusual(path, text, table, name)
    first = span[0] - 1 if span[0] > 0 and not lines[span[0] - 1].strip() else span[0]
    rest = [*found[:index], *found[index + 1:]]
    if rest:
        data[table] = rest
    else:
        data.pop(table, None)
    result = "".join(lines[:first] + lines[span[1]:])
    _same(path, text, table, name, result, data)
    gone = lines[span[0]:span[1]]
    return {"text": result, "diff": [f"-{line.rstrip(chr(10))}" for line in gone],
            "comments": [line.strip() for line in gone if _has_comment(line)]}


def _same(path, text, table, name, result, data):
    """The new text says exactly data, or nothing is written."""
    try:
        same = tomllib.loads(result) == data
    except tomllib.TOMLDecodeError:
        same = False
    if not same:
        raise _unusual(path, text, table, name)
