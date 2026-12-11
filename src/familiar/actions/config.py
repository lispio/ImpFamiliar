# SPDX-License-Identifier: Apache-2.0
"""The configuration of a run: which files it uses, the trust in the project configuration, and a new one."""

import shlex
from pathlib import Path

from .. import config, profiles, project, starter, trust as trusted_files
from ..errors import ConfigError, FamiliarError, UsageError


def check(ctx):
    """Every configuration file this run uses (they were checked when the run was opened)."""
    proj = ctx.project
    return {
        "profile": ctx.profile,
        "chosen_by": ctx.chosen_by,
        "profile_file": str(profiles.path_of(ctx.profile)),
        "user_config": str(ctx.user_path) if ctx.user_path else None,
        "mode": ctx.mode,
        "project_config": str(ctx.project_path) if ctx.project_path else None,
        "project_trusted": trusted_files.is_trusted(ctx.profile, ctx.project_path) if ctx.project_path else None,
        "pipelines_config": str(proj.pipelines.path) if proj and proj.pipelines else None,
        "pipelines_trusted": trusted_files.is_trusted(ctx.profile, proj.pipelines.path)
        if proj and proj.pipelines else None,
        "paths": {name: {"path": str(folder), "from": proj.paths_from[name]} for name, folder in proj.paths.items()}
        if proj else None,
    }


def check_lines(data):
    """The result of check as lines to read (the command line)."""
    text = [
        f"profile:        {data['profile']} (chosen by {data['chosen_by']})",
        f"profile file:   {data['profile_file']}",
        f"user config:    {data['user_config'] or 'none, defaults used'}",
        f"mode:           {data['mode']} (a bare familiar opens it)",
        f"project config: {data['project_config'] or 'none found (familiar.toml here or above, or --config FILE)'}",
    ]
    if data["project_config"]:
        trusted = data["project_trusted"]
        text.append(f"trusted:        {'yes' if trusted else 'no (asked before the first run; familiar config trust)'}")
        if data["pipelines_config"]:
            text.append(f"pipelines:      {data['pipelines_config']}")
            text.append(f"trusted:        {'yes' if data['pipelines_trusted'] else 'no (familiar config trust)'}")
        for name, entry in data["paths"].items():
            text.append(f"path {name + ':':<10}{entry['path']} (from {entry['from']})")
    text.append("configuration OK")
    return text


def need_project(ctx):
    if ctx.project is None:
        raise ConfigError("no project configuration: familiar.toml here or above, --config FILE, "
                          "config in the profile, or a new one: familiar config init")
    return ctx.project


def init(ctx, folder=None):
    """A new familiar.toml in a folder (default: the current one), with one command and examples commented out. A file
    that is there is never changed. instead_of: the file this profile uses in that folder all the same (its config),
    or the one of a folder above that it used there until now (used says which)."""
    folder = (ctx.cwd / Path(folder or ".").expanduser()).resolve()
    if not folder.is_dir():
        raise UsageError(f"{folder}: no such folder")
    path = folder / config.PROJECT_FILE
    named = ctx.profile_data.get("profile", {}).get("config")
    before = config.find_project_file(folder)
    try:
        with path.open("x", encoding="utf-8") as f:  # x: only a new file, also not through a link
            f.write(starter.text(folder.name))
    except FileExistsError:
        raise UsageError(f"{path} is there already: nothing was changed") from None
    except OSError as e:
        raise FamiliarError(f"{path}: cannot be written ({e.strerror})") from None
    ctx.log.info("config init: a new project configuration")
    ctx.log.debug("config init: %s", path)
    used = named is None or Path(named).resolve() == path
    return {"file": str(path), "used": used, "instead_of": str(before) if used and before else None if used else named}


def init_lines(ctx, data):
    """What to do with the new file, as lines to read (the command line and the TUI)."""
    path = Path(data["file"])
    if not data["used"]:
        return [f"warning: profile {ctx.profile} uses {data['instead_of']} in every folder, not the new file",
                "a profile for the new one: " + shlex.join(
                    ["familiar", "profile", "create", "NAME", "--project", str(path.parent), "--project-config",
                     str(path)])]
    lines = [f"in this folder it is used instead of {data['instead_of']}"] if data["instead_of"] else []
    return lines + ["it has one command: familiar run hello", "the rest are examples: open the file and read on"]


def command_lines(proj):
    """The commands of a project configuration, as they are shown before it is trusted."""
    lines = [f"{proj.path} defines these commands:"]
    for command in proj.commands.values():
        marks = [m for m, on in (("shell", command.shell), ("low priority", command.low_priority)) if on]
        lines.append(f"  {command.name}{' (' + ', '.join(marks) + ')' if marks else ''}:")
        lines.extend(f"    {project.show(step)}" for step in command.steps)
    if not proj.commands:
        lines.append("  (none)")
    return lines


def pipeline_lines(pipelines):
    """The pipelines of a project, as they are shown before their file is trusted."""
    lines = [f"{pipelines.path} defines these pipelines:"]
    for pipeline in pipelines.by_name.values():
        lines.append(f"  {pipeline.name}:")
        lines.extend(f"    {step.label()}{' -- ' + shlex.join(step.args) if step.args else ''}"
                     for step in pipeline.steps)
    if not pipelines.by_name:
        lines.append("  (none)")
    return lines


def _ensure(ctx, path, what, lines, yes):
    """Whether the file was trusted already; a new or changed one is shown and asked about, and a no is an error."""
    if trusted_files.is_trusted(ctx.profile, path):
        return True
    if not ctx.ui.confirm(f"Trust {path.name} and let familiar run these {what} in profile {ctx.profile}?", lines,
                          yes):
        ctx.log.info("configuration not trusted: %s", path.name)
        raise FamiliarError(f"{path.name} is not trusted: nothing was run")
    trusted_files.trust(ctx.profile, path)
    ctx.log.info("configuration trusted: %s", path.name)
    return False


def ensure_trusted(ctx, proj, yes=False):
    """Before the commands of a project run: a new or changed file is shown and asked about; no means nothing runs."""
    return _ensure(ctx, proj.path, "commands", command_lines(proj), yes)


def ensure_pipelines_trusted(ctx, proj, yes=False):
    """The same for the file of the pipelines, before one of them runs."""
    return _ensure(ctx, proj.pipelines.path, "pipelines", pipeline_lines(proj.pipelines), yes)


def trust(ctx, yes=False):
    """Trust the project configuration, and the file of its pipelines (a question for each): (their data, whether
    both were trusted already)."""
    proj = need_project(ctx)
    already = ensure_trusted(ctx, proj, yes)
    pipelines = proj.pipelines
    if pipelines:
        already = ensure_pipelines_trusted(ctx, proj, yes) and already
    return {"file": str(proj.path), "pipelines_file": str(pipelines.path) if pipelines else None,
            "trusted": True}, already


def trust_text(data, already):
    """The result of trust as a line to read (the command line and the TUI)."""
    files = [file for file in (data["file"], data["pipelines_file"]) if file]
    return f"{' and '.join(files)} {'is' if len(files) == 1 else 'are'} trusted {'already' if already else 'now'}"
