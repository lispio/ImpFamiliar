# SPDX-License-Identifier: Apache-2.0
"""The card of the project (actions.project): its window with a tab for each part, and the window of one device; and
the dialog for a new project configuration."""

from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Static
from textual.widgets.option_list import Option

from .. import actions
from .info import Drawing, InfoScreen, Row, Section

DEVICES = "Devices"


def project_sections(data, roles, notes):
    """The tabs of the card, as actions.project.show gives it; roles: its Rows; notes: the text, or None. A tab with
    nothing to say is not there."""
    variants = ", ".join(f"{name} ({count})" for name, count in data["variants"].items())
    overview = [
        Row("about", data["help"]), Row("file", data["file"]), Row("trusted", "yes" if data["trusted"] else "no"),
        Row("workdir", data["workdir"]), Row("commands", data["commands"]), Row("variants", variants or None),
        Row("board types", ", ".join(t["name"] for t in data["types"]) or None)]
    overview += [Row(f"path {name}", entry["path"]) for name, entry in data["paths"].items()]
    overview += [Row("warning", problem, kind="warning") for problem in data["problems"]]
    devices = []
    for group, rows in actions.run.grouped(data["devices"]):
        if group:
            devices.append(f"── {group} ({len(rows)}) ──")
        devices += [Row(r["name"], r["help"], kind="name") for r in rows]
    sections = (
        Section("Overview", tuple(overview)),
        Section(DEVICES, tuple(devices)),
        Section("Parts", tuple(Row(p["name"], ", ".join(p["devices"]), kind="name") for p in data["parts"])),
        Section("Roles and boards", tuple(roles)),
        Section("Docs", tuple(Row(d["name"], d["link"], kind="name") for d in data["docs"])),
        Section("Notes", (notes,) if notes else ()),
    )
    return [section for section in sections if section.rows]


def device_sections(data):
    """One device, as actions.project.device gives it."""
    sections = [Section("DEVICE", (Row("help", data["help"]), Row("group", data["group"]), Row("board", data["board"]),
                                   Row("docs", data["docs"], data["docs_problem"])))]
    if data["parts"]:
        sections.append(Section("PARTS", tuple(data["parts"])))
    if data["wiring"]:
        sections.append(Section(f"WIRING ({data['wiring']['file']})",
                                (Drawing("\n".join(actions.project.text_lines(data["wiring"]))),)))
    return sections


class ProjectScreen(InfoScreen):
    """The card of the project. Enter or a click on a device calls opened(its name): its window comes over this one."""

    DEFAULT_CSS = """
    ProjectScreen OptionList { height: auto; border: none; padding: 0; background: $surface; }
    ProjectScreen OptionList:focus { border: none; }
    """

    def __init__(self, title, sections, opened):
        super().__init__(title, sections, tabs=True)
        self.opened = opened

    def _rows(self, section):
        if section.title != DEVICES:
            yield from super()._rows(section)
            return
        width = max(len(row.label) for row in section.rows if isinstance(row, Row))
        yield OptionList(*(
            Option(Content(row), disabled=True) if isinstance(row, str)
            else Option(Content(f"{row.label:<{width}}  {row.value or ''}".rstrip()), id=row.label)
            for row in section.rows))

    def on_tabbed_content_tab_activated(self, event):
        """The devices have the focus in their tab, so Up, Down and Enter choose one; elsewhere Close has it."""
        devices = event.pane.query(OptionList)
        (devices.first() if devices else self.query_one("#close")).focus()

    def on_option_list_option_selected(self, event):
        self.opened(event.option.id)


class NewProjectScreen(ModalScreen):
    """The folder of a new familiar.toml: dismissed with it (Enter, Create), or None (Esc, Cancel)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]
    DEFAULT_CSS = """
    NewProjectScreen { align: center middle; }
    NewProjectScreen > Vertical { width: 90; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
                                  background: $surface; }
    NewProjectScreen .title { text-style: bold; margin-bottom: 1; }
    NewProjectScreen .hint { color: $text-muted; }
    NewProjectScreen Horizontal { height: auto; margin-top: 1; }
    NewProjectScreen Button { margin-right: 2; }
    """

    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def compose(self):
        with Vertical():
            yield Static("create a configuration of a project (familiar.toml)", classes="title", markup=False)
            yield Static("the folder of the project; a file that is there is never changed", classes="hint",
                         markup=False)
            yield Input(self.folder, placeholder="e.g. ~/src/my-project", id="folder")
            with Horizontal():
                yield Button("Create", id="create")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event):
        self.dismiss(event.value.strip())

    def on_button_pressed(self, event):
        self.dismiss(self.query_one(Input).value.strip() if event.button.id == "create" else None)
