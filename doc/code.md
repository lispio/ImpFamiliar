# Code

How familiar is made, for work on familiar itself. To use it, read [getting started](getting-started.md).

The pages below are made from the source: what each module says of itself, then all its public functions, classes and
methods, with a link to the source of each.

| Part | What is there |
|---|---|
| [Command line](code-cli.md) | A view: reads the arguments, calls an action, prints its result and gives the exit code. |
| [TUI](code-tui.md) | The other view, in a window: the same actions, their questions as dialogs. |
| [Actions](code-actions.md) | One function for each command, the same for both views. The trust, the questions before a board is interrupted and the log are here, so no view can skip them. |
| [Core](code-core.md) | What the actions are made of: the configuration, the profiles, the boards, the ports, the running of programs. |

A view uses the actions, an action uses the core; never the other way round.

## Where the code goes

The core is split by topic. Each topic is a package. Its `__init__.py` only says what the package is and which
modules it has (a docstring, no code); the code is in the modules inside.

| Package | What is there | Modules |
|---|---|---|
| `common` | What the rest shares and what belongs to no topic: errors and exit codes, where familiar keeps its files, the log, templates, running programs, questions, the Ui. | `ask`, `errors`, `log`, `paths`, `runner`, `template`, `ui` |
| `config` | The configuration files: reading and checking them, the profiles, the trust, a new project configuration. | `schema`, `reading`, `writing`, `validate`, `profiles`, `starter`, `trust` |
| `history` | The histories of the boards and of the pipelines, and the file format both use. | `board_history`, `pipelines`, `journal` |
| `archive` | The builds kept after every run of a command with `archive_flash` or `archive_info`: their folders, `build.json`, the copies of the files, the limit. It knows folders and files, not the project: the action gives it the paths. | `store`, `snapshot`, `transfer`, `tags` |
| `boards` | The board types, the collection, the ports, choosing a board, the monitor. | `catalog`, `inventory`, `usb`, `pick`, `ports`, `monitor` |
| `project` | The project configuration: variants, commands, board types and roles; its card and its pipelines. The file of the pipelines belongs to the project: the project configuration names it, and it is read together with it. | `model`, `loading`, `fill`, `adding`, `card`, `pipeline` |
| `utils` | The run (profile, files, log, output) and the check of the environment. Unlike `common`, it uses several packages, so it belongs to none of them. | `context`, `doctor` |

A module imports from its own package and from the levels below its own, never from above:

| Level | Packages |
|---|---|
| 7 | `cli`, `tui` (the command line also starts the TUI: `familiar tui`) |
| 6 | `actions` |
| 5 | `utils` |
| 4 | `project` |
| 3 | `boards` |
| 2 | `config`, `history`, `archive` |
| 1 | `common`: it imports nothing outside itself |

When something new is added:

- Code of one topic goes into the package of that topic.
- A new topic gets a package of its own, made the same way. Its action goes to `actions/`, its command to
  `cli/commands.py`, its dialogs to `tui/dialogs/`.
- A module of the actions is named for its group of commands, with the prefix `act_`: `actions.act_board` for
  `familiar board ...`, `actions.act_doctor` for `familiar doctor`. The prefix keeps it apart from the package of
  its topic (`boards`, `utils.doctor`) and from a variable of the same name (`board`).
- A module that grows too long becomes a package of the same name: its code goes to modules inside, and the code
  that uses it imports those (`from familiar.project import loading`, then `loading.load(...)`).
- A module is named for what it holds, with a name that is not a variable of the code that uses it:
  `boards.inventory`, not `boards.collection` (`collection = inventory.load()`).
- Code that several packages need and that belongs to none of them goes to `common`, but only if it imports nothing
  outside `common`. Otherwise it belongs to a level above.
- The `__init__.py` of a package does not import the names of its modules again for others. Import the module
  where it is (`from familiar.boards import usb`), so that a test that replaces a function
  (`monkeypatch.setattr(usb, "scan", ...)`) replaces the one that is used. Only `familiar.actions` imports its
  modules, so that a view reaches each one as `actions.act_NAME`.

### The same name in several places

One topic is seen from every layer, so its name comes back in each of them: the core knows what a thing is, the
action what a command does with it, the view how it is shown. Which file to open depends on the question.

The pipelines are in six places; the action is a package of three modules:

| Module | Layer | What is there | Open it when |
|---|---|---|---|
| `familiar.project.pipeline` | core | The file of the pipelines (`pipelines.toml`): reading and checking it, a pipeline and its steps (`Pipelines`, `Pipeline`, `Step`), a step given as text (`read_step`), the text of a new entry. No board, no program, no question. | what may be written in the file, or what a step means |
| `familiar.actions.act_pipeline.listing` | action | `familiar pipeline list / create`: the list, the details of one (for the TUI), what the steps of a new one may be made of, a new pipeline written at the end of the file (a new file only after a question). `familiar pipeline run` is the two modules below. | what a command does with the pipelines |
| `familiar.actions.act_pipeline.planning` | action | What a pipeline would run on which boards (`plan`), the dry run. Reads the boards that are connected, runs nothing. | which board a step goes to, why a board is missing |
| `familiar.actions.act_pipeline.execution` | action | Running a plan: the question before the first step, the steps one after another, what works at once, how it ended. | what happens while a pipeline runs |
| `familiar.history.pipelines` | core | The file of the history of the pipelines (`pipeline-history.jsonl`): a line for each run and step, reading them back. | what is written down after a run |
| `familiar.actions.act_pipeline_history` | action | `familiar pipeline history`: what a run writes down, and the runs as they are shown. | what the history command shows |
| `familiar.tui.pipeline` | view | The rows of the panel of the pipelines and of their steps, the details and the history as sections. | how the TUI shows the pipelines |
| `familiar.tui.dialogs.new_pipeline` | view | The window of a new pipeline and the form of one step. | how the TUI asks for a new pipeline |

In short: `project.pipeline` is the file, `actions.act_pipeline` is what is done with it, `history.pipelines` is
what is left after a run, `tui.pipeline` is how it looks.

Other names that come back in several layers:

| Name | Core | Action | View |
|---|---|---|---|
| boards | `boards.catalog`, `boards.inventory`, `boards.usb`: types, collection, connected ports | `actions.act_board`: `familiar board ...` | `tui.dialogs.board`: the windows of a board |
| monitor | `boards.monitor`: reading a serial port | `actions.act_monitor`: `familiar board monitor`, the restart, the reconnect | the tiles of `tui.output` |
| config | `config`: reading and checking the files | `actions.act_config`: `familiar config ...` | |
| history | `history`: the files of the histories | `actions.act_history`: `familiar board history` | |
| archive | `archive`: the folders and files of the kept builds, their two parts, a build copied and checked (`archive.transfer`), the tag of a build checked (`archive.tags`); `[archive] keep` read by `project.loading` | `actions.act_archive`: what a run keeps, `familiar archive info`, `list`, `add`, `remove`, `tag`, the build that `familiar archive flash` flashes and its checks (`choose`), the builds that go to the archive by themselves (`keep_pattern`) | the folder in `tui.dialogs.paths` |
| project | `project`: the project configuration | `actions.act_project`: `familiar project`, the card | `tui.dialogs.project`, `tui.app.project` |
| doctor | `utils.doctor`: the checks | `actions.act_doctor`: `familiar doctor` and its lines | |
| ui | `common.ui`: what a Ui is, the one of the terminal | | `tui.ui`: the Ui of the TUI, its dialogs |
| paths | `common.paths`: where familiar keeps its files | | `tui.dialogs.paths`: the paths of a profile |

```{toctree}
:hidden:

Command line <code-cli>
TUI <code-tui>
Actions <code-actions>
Core <code-core>
Index of all names <genindex>
```
