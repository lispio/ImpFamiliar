# SPDX-License-Identifier: Apache-2.0
"""The roles: those of the project ([[roles]]) and those defined in a profile, what each means, and the boards with
each. The role of a board is set in familiar.actions.act_board.

What a role means is the user's own text, as a note: it never goes to the log.
"""

from ..boards import inventory
from ..config import profiles
from ..common.errors import UsageError


def project_roles(ctx):
    """{role: what it means}: the roles of the project's [[roles]], {} without them."""
    return dict(ctx.project.roles) if ctx.project else {}


def allowed_roles(ctx):
    """{role: what it means ("" when not said)}: the roles of the project, then those defined in the profile of this
    run; {} when none is defined: then any name is allowed."""
    found = project_roles(ctx)
    for role, meaning in profiles.defined_roles(ctx.profile).items():
        found.setdefault(role, meaning)
    return found


HELP_MAX = inventory.NOTE_MAX


def _check_help(meaning):
    """What a role means: one line, at most HELP_MAX characters."""
    if any(ord(c) < 32 or ord(c) == 127 for c in meaning):
        raise UsageError("what a role means is one line of text, without control characters (tabs, new lines)")
    if len(meaning) > HELP_MAX:
        raise UsageError(f"what a role means has at most {HELP_MAX} characters (this one: {len(meaning)})")


def _role_row(ctx, role):
    """What add_role and set_role_help return: the role, what it means, where it is defined."""
    meaning = allowed_roles(ctx).get(role)
    return {"name": role, "help": meaning or None, "source": "project" if role in project_roles(ctx) else "profile"}


def _not_of_the_project(ctx, role, what):
    if role in project_roles(ctx):
        raise UsageError(f"{role} is a role of {ctx.project.path.name}: {what} there")


def add_role(ctx, role, meaning=""):
    """Define a role in the profile of this run, with what it means (may be empty). What it means is the user's own
    text, as a note: it never goes to the log, only that the role was added."""
    inventory.check_name(role, "role")
    meaning = (meaning or "").strip()
    _check_help(meaning)
    _not_of_the_project(ctx, role, "it is defined")
    if role in profiles.defined_roles(ctx.profile):
        raise UsageError(f"role '{role}' is defined already; what it means: familiar role help {role} TEXT")
    profiles.set_defined_role(ctx.profile, role, meaning)
    ctx.log.info("role added: %s", role)
    return _role_row(ctx, role)


def set_role_help(ctx, role, meaning=""):
    """What a role of the profile means (empty: not said)."""
    meaning = (meaning or "").strip()
    _check_help(meaning)
    _not_of_the_project(ctx, role, "change what it means")
    if role not in profiles.defined_roles(ctx.profile):
        raise UsageError(f"no role '{role}' defined in profile {ctx.profile}; see: familiar role list")
    profiles.set_defined_role(ctx.profile, role, meaning)
    ctx.log.info("role help changed: %s", role)
    return _role_row(ctx, role)


def remove_role(ctx, role):
    """Take a role of the profile away; not while a board has it (as its role or an extra one)."""
    _not_of_the_project(ctx, role, "take it away")
    if role not in profiles.defined_roles(ctx.profile):
        raise UsageError(f"no role '{role}' defined in profile {ctx.profile}; see: familiar role list")
    users = sorted({b for b, r in profiles.roles(ctx.profile).items() if r == role}
                   | {b for b, listed in profiles.extra_roles(ctx.profile).items() if role in listed})
    if users:
        raise UsageError(f"role '{role}' is used by: {', '.join(users)}; take it away from them first "
                         f"(familiar board role BOARD --clear, or --remove-extra {role})")
    profiles.set_defined_role(ctx.profile, role, None)
    ctx.log.info("role removed: %s", role)
    return {"name": role}


def roles(ctx):
    """familiar role list: the roles of the project, then those defined in the profile of this run, then the other
    roles boards have in it; for each, what it means, where it is defined (source: "project", "profile", None), and
    the boards with it as their role and as an extra role. allowed is False for a role not defined while others are
    (with none defined, any name is allowed)."""
    defined = allowed_roles(ctx)
    from_project = project_roles(ctx)
    own, extra = profiles.roles(ctx.profile), profiles.extra_roles(ctx.profile)
    used = set(own.values()) | {r for listed in extra.values() for r in listed}
    names = list(defined) + sorted(used - set(defined))
    return [{"name": role, "help": defined.get(role) or None,
             "source": "project" if role in from_project else "profile" if role in defined else None,
             "allowed": not defined or role in defined,
             "boards": sorted(b for b, r in own.items() if r == role),
             "extra_boards": sorted(b for b, listed in extra.items() if role in listed)}
            for role in names]


def no_roles(profile):
    return f"no roles: none defined (familiar role add NAME) and no board has a role in profile {profile}"


def role_about(row, file, profile):
    """(what it means, [where it is from, the boards with it]) of a row of roles(); file: the project's file name."""
    meaning = row["help"] or ""
    if not row["allowed"]:
        meaning = f"warning: not defined; add it: familiar role add {row['name']}"
    parts = [{"project": f"from {file}", "profile": f"from profile {profile}"}.get(row["source"])]
    if row["boards"]:
        parts.append(f"role of: {', '.join(row['boards'])}")
    if row["extra_boards"]:
        parts.append(f"extra role of: {', '.join(row['extra_boards'])}")
    if not row["boards"] and not row["extra_boards"]:
        parts.append("no board has it")
    return meaning, [p for p in parts if p]


def roles_lines(rows, file, profile):
    """The lines of familiar role list, from the rows of roles()."""
    if not rows:
        return [no_roles(profile)]
    width = max(len(r["name"]) for r in rows)
    lines = []
    for r in rows:
        meaning, parts = role_about(r, file, profile)
        lines += [f"{r['name']:<{width}}  {meaning}".rstrip(), "    " + "; ".join(parts)]
    return lines
