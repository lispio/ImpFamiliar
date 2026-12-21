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

```{toctree}
:hidden:

Command line <code-cli>
TUI <code-tui>
Actions <code-actions>
Core <code-core>
Index of all names <genindex>
```
