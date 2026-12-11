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
    """The commands and pipelines of a project configuration, as they are shown before it is trusted."""
    lines = [f"{proj.path} defines these commands:"]
    for command in proj.commands.values():
        marks = [m for m, on in (("shell", command.shell), ("low priority", command.low_priority)) if on]
        lines.append(f"  {command.name}{' (' + ', '.join(marks) + ')' if marks else ''}:")
        lines.extend(f"    {project.show(step)}" for step in command.steps)
    if not proj.commands:
        lines.append("  (none)")
    if proj.pipelines:
        lines.append("and these pipelines:")
    for pipeline in proj.pipelines.values():
        lines.append(f"  {pipeline.name}:")
        lines.extend(f"    {step.label()}{' -- ' + shlex.join(step.args) if step.args else ''}"
                     for step in pipeline.steps)
    return lines


def ensure_trusted(ctx, proj, yes=False):
    """Before the commands of a project run: a new or changed file is shown and asked about; no means nothing runs."""
    if trusted_files.is_trusted(ctx.profile, proj.path):
        return
    question = f"Trust {proj.path.name} and let familiar run these commands in profile {ctx.profile}?"
    if not ctx.ui.confirm(question, command_lines(proj), yes):
        ctx.log.info("configuration not trusted: %s", proj.path.name)
        raise FamiliarError(f"{proj.path.name} is not trusted: nothing was run")
    trusted_files.trust(ctx.profile, proj.path)
    ctx.log.info("configuration trusted: %s", proj.path.name)


def trust(ctx, yes=False):
    """Trust the project configuration: (its data, whether it was trusted already)."""
    proj = need_project(ctx)
    already = trusted_files.is_trusted(ctx.profile, proj.path)
    if not already:
        ensure_trusted(ctx, proj, yes)
    return {"file": str(proj.path), "trusted": True}, already
