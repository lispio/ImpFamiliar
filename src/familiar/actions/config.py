# SPDX-License-Identifier: Apache-2.0
"""The configuration of a run: which files it uses, and the trust in the project configuration."""

from .. import profiles, project, trust as trusted_files
from ..errors import ConfigError, FamiliarError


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
    """The result of check as lines to read (the command line and the TUI)."""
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
                          "or config in the profile")
    return ctx.project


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
