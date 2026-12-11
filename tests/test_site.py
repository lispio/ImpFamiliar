# SPDX-License-Identifier: Apache-2.0
"""The site of the documentation (doc/conf.py). Sphinx checks the links; it does not say that a module is missing."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOT_SHOWN = {"familiar", "familiar.__main__"}  # the version; python -m familiar, which runs when it is imported


def test_every_module_is_on_a_page_of_the_code_once():
    files = (ROOT / "src" / "familiar").rglob("*.py")
    modules = {".".join(f.relative_to(ROOT / "src").with_suffix("").parts).removesuffix(".__init__") for f in files}
    shown = [name for page in (ROOT / "doc").glob("code-*.md")
             for name in re.findall(r"automodule:: (\S+)", page.read_text(encoding="utf-8"))]
    assert sorted(shown) == sorted(modules - NOT_SHOWN)
