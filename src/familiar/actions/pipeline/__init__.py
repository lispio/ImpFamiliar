# SPDX-License-Identifier: Apache-2.0
"""The pipelines of the project configuration (familiar.project.pipeline): their list, a new one, what one would run
on which boards, and running it.

A run asks once, before its first step: with the whole list, the boards that are missing, and what happens to the ones
that are not. Then the steps go one after another; the first that does not end well ends the pipeline.

What is parallel in a step (its boards, the steps of its group) works at once, each in a thread with a Ui of its own
(Ui.part). One that fails does not stop the others: a flash that is cut off may leave a board without its program.

Here: the list, the details, a new pipeline. What one would run on which boards: planning; running it: execution.
Their functions for the views are here too (plan, dry_run, lines, run, summary, ...)."""

from ... import boards, config as config_file, project
from ...common.errors import ConfigError, FamiliarError, UsageError
from ...project import pipeline
from .. import board, config, pipeline_history, script
from .execution import run, summary  # noqa: F401
from .planning import _commands, _find, _of, _step_data, dry_run, heading, lines, numbered, plan  # noqa: F401

FILE = "pipelines.toml"  # the file made with the first pipeline of a project


def list_all(ctx):
    """The pipelines of the project: name, help, the steps in a few words each (a group: "flash a + flash b"), the
    last run (None: none yet)."""
    found, latest = _of(ctx, config.need_project(ctx)), pipeline_history.latest(ctx)
    rows = []
    for p in found.values():
        last = latest.get(p.name)
        rows.append({"name": p.name, "help": p.help,
                     "steps": [" + ".join(s.label() for s in group) for group in pipeline.grouped(p.steps)],
                     "last_run": last and {key: last[key] for key in ("time", "result", "seconds")}})
    return rows


def _script_rows(ctx):
    """The scripts a step may run, by the name it gives them: with the folder when two have the same one."""
    try:
        rows, _ = script.list_all(ctx)
    except (FamiliarError, OSError):  # no scripts folder: no scripts
        return []
    names = [row["name"] for row in rows]
    return [{"name": row["name"] if names.count(row["name"]) == 1 else f"{row['folder']}/{row['name']}",
             "help": row["help"] or None} for row in rows]


def choices(ctx):
    """What the steps of a new pipeline may be made of, for a form: the commands with their variants, the scripts, the
    pipelines another one can run, and the boards of the collection with their roles in this profile."""
    proj = config.need_project(ctx)
    commands = [{"name": c.name, "help": c.help or None, "board": c.board, "args": c.args,
                 "variants": [{"name": v.name, "role": v.values.get("role")} for v in proj.variants[c.variant].values()]
                 if c.variant else []} for c in proj.commands.values()]
    found = proj.pipelines.by_name.values() if proj.pipelines else ()
    collection = boards.load()
    connected = {b.name for b in (boards.board_of(ports[0], collection)
                                  for ports in boards.connected(board.types(ctx), collection)) if b}
    return {"commands": commands, "scripts": _script_rows(ctx),
            "pipelines": [{"name": p.name, "help": p.help or None} for p in found
                          if not any(step.kind == "pipeline" for step in p.steps)],
            "boards": [{"name": b.name, "type": b.type, "role": board.role_of(ctx, b.name),
                        "extra_roles": board.extra_roles_of(ctx, b.name), "connected": b.name in connected}
                       for b in collection.values()]}


def create(ctx, name, steps, about="", dry_run=False, yes=False):
    """familiar pipeline create: a new pipeline at the end of the file of them; steps: entries (pipeline.read_step).
    What is in the file stays as it is. A project without such a file gets one, named in its configuration, after a
    question. The trust does not change: familiar asks about a changed file before the next run."""
    proj = config.need_project(ctx)
    values = project.BUILTINS + tuple(proj.paths)
    new_file = proj.pipelines is None
    path = proj.folder / FILE if new_file else proj.pipelines.path
    try:
        if new_file and (path.exists() or path.is_symlink()):
            raise UsageError(f'{path} is there, but {proj.path.name} does not name it: add pipelines = "{FILE}" to its '
                             "[project]; nothing was written")
        head = pipeline.head_text(proj.card.name or proj.folder.name) if new_file else ""
        text = pipeline.added(proj, path, head or path.read_bytes().decode(), values, name, about, steps)
        data = {"name": name, "file": str(path), "new_file": new_file, "written": not dry_run, "text": text}
        if dry_run:
            return data
        if new_file:
            if not ctx.ui.confirm(f'Make {FILE} and name it in {proj.path.name} (pipelines = "{FILE}")?',
                                  [f"{proj.path.name} names no file of pipelines yet"], yes):
                raise FamiliarError("nothing was written")
            with path.open("x", encoding="utf-8") as f:
                f.write(head + text)
            try:
                config_file.set_value(proj.path, "project", "project", "pipelines", FILE)
            except ConfigError:
                path.unlink()  # made just now, and nothing names it
                raise
        else:
            with path.open("a", encoding="utf-8") as f:  # at the end: the rest of the file is not written again
                f.write(text)
    except UnicodeDecodeError:
        raise ConfigError(f"{path}: not a text file (UTF-8)") from None
    except OSError as e:
        raise FamiliarError(f"{path}: cannot be written ({e.strerror})") from None
    ctx.log.info("pipeline created: %s", name)
    return data


def create_lines(data):
    """The result of create as lines to read (the command line and the TUI)."""
    if not data["written"]:
        return [f"{data['file']}{' (a new file)' if data['new_file'] else ''} would get:", *data["text"].splitlines()]
    return [f"pipeline '{data['name']}' added to {data['file']}",
            f"see what it would run: familiar pipeline run {data['name']} --dry-run"]


def details(ctx, name):
    """A pipeline as it is written, with what each step runs; no board is looked for (that is plan)."""
    proj = config.need_project(ctx)
    found = _find(ctx, proj, name)

    def row(step):
        try:
            commands, problem = _commands(ctx, proj, step), None
        except FamiliarError as e:  # a script that is not there
            commands, problem = [], str(e)
        return {**_step_data(step), "steps": commands, "problem": problem,
                "inner": [row(s) for s in step.inner.steps] if step.inner else None}

    return {"name": found.name, "help": found.help, "file": str(proj.pipelines.path),
            "steps": [row(step) for step in found.steps]}
