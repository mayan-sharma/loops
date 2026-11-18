"""User commands: users, user-add, set-role, deactivate."""

from __future__ import annotations

from deskq.formatters import format_user, format_user_list


def register(sub) -> None:
    p = sub.add_parser("users", help="list users")
    p.add_argument("--all", action="store_true", help="include deactivated users")
    p.set_defaults(handler=cmd_users)

    p = sub.add_parser("user-add", help="add a user")
    p.add_argument("username")
    p.add_argument("--role", required=True)
    p.add_argument("--name", default="", help="display name")
    p.set_defaults(handler=cmd_user_add)

    p = sub.add_parser("set-role", help="change a user's role")
    p.add_argument("username")
    p.add_argument("role")
    p.set_defaults(handler=cmd_set_role)

    p = sub.add_parser("deactivate", help="deactivate a user")
    p.add_argument("username")
    p.set_defaults(handler=cmd_deactivate)


def cmd_users(ctx, actor, args) -> str:
    return format_user_list(ctx.users.list(actor, include_inactive=args.all))


def cmd_user_add(ctx, actor, args) -> str:
    user = ctx.users.add(actor, args.username, args.name, args.role)
    return f"Added {format_user(user)}"


def cmd_set_role(ctx, actor, args) -> str:
    user = ctx.users.set_role(actor, args.username, args.role)
    return f"{user.username} is now {user.role.value}"


def cmd_deactivate(ctx, actor, args) -> str:
    user = ctx.users.deactivate(actor, args.username)
    return f"Deactivated {user.username}"
