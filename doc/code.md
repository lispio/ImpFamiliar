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

The core is split by topic. Each topic is a package: its main module is the package's `__init__.py`, the modules
that belong to it are inside.

| Package | What is there |
|---|---|
| `common` | What the rest shares and what belongs to no topic: errors and exit codes, where familiar keeps its files, the log, templates, running programs, questions, the Ui. |
| `config` | The configuration files: reading and checking them, the profiles, the trust, a new project configuration. |
| `history` | The histories of the boards and of the pipelines, and the file format both use. |
| `boards` | The board types, the collection, the ports, choosing a board, the monitor. |
| `project` | The project configuration: variants, commands, board types and roles; its card and its pipelines. The file of the pipelines belongs to the project: the project configuration names it, and it is read together with it. |
| `context`, `doctor` | One module each: the run (profile, files, log, output) and the check of the environment. Each uses several packages, so it belongs to none of them. |

A module imports from its own package and from the levels below its own, never from above:

| Level | Packages |
|---|---|
| 7 | `cli`, `tui` (the command line also starts the TUI: `familiar tui`) |
| 6 | `actions` |
| 5 | `context`, `doctor` |
| 4 | `project` |
| 3 | `boards` |
| 2 | `config`, `history` |
| 1 | `common`: it imports nothing outside itself |

When something new is added:

- Code of one topic goes into the package of that topic.
- A new topic gets a package of its own, made the same way. Its action goes to `actions/`, its command to
  `cli/commands.py`, its dialogs to `tui/dialogs/`.
- A module that grows too long becomes a package of the same name; `from familiar import name` stays as it is.
- Code that several packages need and that belongs to none of them goes to `common`, but only if it imports nothing
  outside `common`. Otherwise it belongs to a level above.
- The `__init__.py` of a core package does not import the names of its modules again for others. Import the module
  where it is (`from familiar.boards import ports`), so that a test that replaces a function replaces the one that is
  used.

### The same name in several places

One topic is seen from every layer, so its name comes back in each of them: the core knows what a thing is, the
action what a command does with it, the view how it is shown. Which file to open depends on the question.

The pipelines are in six places; the action is a package of three modules:

| Module | Layer | What is there | Open it when |
|---|---|---|---|
| `familiar.project.pipeline` | core | The file of the pipelines (`pipelines.toml`): reading and checking it, a pipeline and its steps (`Pipelines`, `Pipeline`, `Step`), a step given as text (`read_step`), the text of a new entry. No board, no program, no question. | what may be written in the file, or what a step means |
| `familiar.actions.pipeline` | action | `familiar pipeline list / create / run`: the list, the details of one (for the TUI), a new pipeline written at the end of the file (a new file only after a question); `run` goes through the two modules below. | what a command does with the pipelines |
| `familiar.actions.pipeline.planning` | action | What a pipeline would run on which boards (`plan`), the dry run. Reads the boards that are connected, runs nothing. | which board a step goes to, why a board is missing |
| `familiar.actions.pipeline.execution` | action | Running a plan: the question before the first step, the steps one after another, what works at once, how it ended. | what happens while a pipeline runs |
| `familiar.history.pipelines` | core | The file of the history of the pipelines (`pipeline-history.jsonl`): a line for each run and step, reading them back. | what is written down after a run |
| `familiar.actions.pipeline_history` | action | `familiar pipeline history`: what a run writes down, and the runs as they are shown. | what the history command shows |
| `familiar.tui.pipeline` | view | The rows of the panel of the pipelines and of their steps, the details and the history as sections. | how the TUI shows the pipelines |
| `familiar.tui.dialogs.new_pipeline` | view | The window of a new pipeline and the form of one step. | how the TUI asks for a new pipeline |

In short: `project.pipeline` is the file, `actions.pipeline` is what is done with it, `history.pipelines` is what is
left after a run, `tui.pipeline` is how it looks.

Other names that come back in several layers:

| Name | Core | Action | View |
|---|---|---|---|
| boards | `boards`: types, collection, ports | `actions.board`: `familiar board ...` | `tui.dialogs.board`: the windows of a board |
| monitor | `boards.monitor`: reading a serial port | `actions.monitor`: `familiar board monitor`, the restart, the reconnect | the tiles of `tui.output` |
| config | `config`: reading and checking the files | `actions.config`: `familiar config ...` | |
| history | `history`: the files of the histories | `actions.history`: `familiar board history` | |
| project | `project`: the project configuration | `actions.project`: `familiar project`, the card | `tui.dialogs.project`, `tui.app.project` |
| doctor | `doctor`: the checks | `actions.doctor`: `familiar doctor` and its lines | |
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
