# SPDX-License-Identifier: Apache-2.0
"""The tag of a build: a name of its version the user gives it, or none (v0.1.0, v0.1.0-rc1). It is not its ID and
is not in a folder name: it can be changed later. A name git would not take for a tag (git check-ref-format,
checked here without git) is a warning, not an error; a control character is refused, as the tag is shown in the
terminal and written to the log."""

import unicodedata

from ..common.errors import UsageError

_CONTROL = {"Cc", "Cf", "Zl", "Zp"}  # control and format characters, line and paragraph separators
_CHARACTERS = {" ": "a space", "~": "~", "^": "^", ":": ":", "?": "?", "*": "*", "[": "[", "\\": "\\"}


def control(text):
    """The first control character in text, as U+XXXX; None: there is none."""
    found = next((char for char in text if unicodedata.category(char) in _CONTROL), None)
    return f"U+{ord(found):04X}" if found is not None else None


def check(tag):
    """What is wrong with tag (not empty) for git, as warnings; a UsageError for a control character in it."""
    found = control(tag)
    if found:
        raise UsageError(f"a tag cannot hold a control character ({found}); nothing was done")
    found = [shown for char, shown in _CHARACTERS.items() if char in tag]
    for part, shown in (("..", ".."), ("@{", "@{"), ("//", "//")):
        if part in tag:
            found.append(shown)
    if tag == "@":
        found.append("only @")
    if tag.startswith(("-", ".", "/")):
        found.append(f"it starts with {tag[0]}")
    if tag.endswith((".", "/")):
        found.append(f"it ends with {tag[-1]}")
    if any(p.startswith(".") for p in tag.split("/")[1:]):
        found.append("a part after / starts with .")
    if any(p.endswith(".lock") for p in tag.split("/")):
        found.append("it or a part before / ends with .lock")
    if not found:
        return []
    return [f"WARNING: the tag {tag!r} is not a name git takes for a tag ({', '.join(found)}); it is kept as it is"]
