# SPDX-License-Identifier: Apache-2.0
"""The site of the documentation (Sphinx), made of the same .md files that are read on GitHub; English only.

    pip install -e ".[tui,docs]"
    sphinx-build -W doc build/site      # -W: a wrong link is an error; then open build/site/index.html
"""

import re
from pathlib import Path

from familiar import __version__

ROOT = Path(__file__).resolve().parent.parent
GITHUB = "https://github.com/lispio/ImpFamiliar/blob/main/"
INCLUDED = {"README.md": "index.md", "CHANGELOG.md": "changelog.md"}  # a file of the root -> its page

project = "ImpFamiliar"
release = version = __version__
extensions = ["myst_parser", "sphinx.ext.autodoc", "sphinx.ext.viewcode"]  # the .md files; the code, its source
exclude_patterns = ["*.pl.md"]
myst_heading_anchors = 3  # the links to headings, as on GitHub: #the-monitor
highlight_language = "text"  # a block that names no language
smartquotes = False  # --json stays --json

autodoc_default_options = {"members": True, "undoc-members": True, "member-order": "bysource"}
autodoc_inherit_docstrings = False  # only what is written in familiar, not in Textual
autodoc_preserve_defaults = True
toc_object_entries = False  # the contents of a page: its modules, not every function

html_theme = "furo"
html_title = f"{project} {release}"
html_show_copyright = False
html_copy_source = False


def site_links(text, folder):
    """The links of a .md file of folder, as they are on the site: to a page, or to GitHub for what is not on it
    (the Polish files, the examples, the license). A link to a missing file stays: Sphinx says that it is wrong."""
    def changed(match):
        link, hash_, anchor = match[1].partition("#")
        path = (folder / link).resolve()
        if not link or ":" in link or not path.exists():
            return match[0]
        name = path.relative_to(ROOT).as_posix()
        if name in INCLUDED:
            name = INCLUDED[name]
        elif name.startswith("doc/") and not name.endswith(".pl.md"):
            name = name.removeprefix("doc/")
        else:
            name = GITHUB + name
        return f"]({name}{hash_}{anchor})"

    return re.sub(r"\]\(([^)\s]+)\)", changed, text)


def on_page(app, name, source):
    source[0] = site_links(source[0], ROOT / "doc")


def on_include(app, path, name, source):
    source[0] = site_links(source[0], (ROOT / "doc" / path).resolve().parent)


def as_rst(lines):
    """A docstring is plain text, Sphinx reads reStructuredText: its paragraphs are paragraphs, without any markup,
    and what is indented (an example, a table) is a block shown as it is."""
    made, indented = [], False
    for block in re.split(r"\n\s*\n", "\n".join(lines).strip("\n")):
        if block.startswith(" "):
            made += ([""] if indented else ["::", ""]) + block.split("\n")
            indented = True
        elif block:
            text = re.sub(r"([\\*`|_:])", r"\\\1", " ".join(block.split()))
            made += ["", "\\ " + text, ""]  # "\\ " is nothing: what follows is never a list or a title
            indented = False
    return made + [""]


def on_docstring(app, what, name, obj, options, lines):
    if what == "class" and lines and lines[0].startswith(f"{obj.__name__}("):
        lines.clear()  # written by dataclass: the signature again
    lines[:] = as_rst(lines)


def on_member(app, what, name, obj, skip, options):
    """Only functions, classes, methods and properties: no styles, key tables or fields (they are in the signature)."""
    return None if callable(obj) or isinstance(obj, property) else True


def setup(app):
    app.connect("source-read", on_page)
    app.connect("include-read", on_include)
    app.connect("autodoc-process-docstring", on_docstring)
    app.connect("autodoc-skip-member", on_member)
