"""``add-member`` and ``members``."""

from __future__ import annotations

from shelfmate.formatters.member_view import render_members


def register(sub) -> None:
    p = sub.add_parser("add-member", help="register a member")
    p.add_argument("name", metavar="NAME")
    p.add_argument("--email")
    p.set_defaults(handler=cmd_add_member)

    p = sub.add_parser("members", help="list members")
    p.set_defaults(handler=cmd_members)


def cmd_add_member(ctx, args) -> str:
    member = ctx.members.register(args.name, args.email)
    return ctx.t("member.added", id=member.id, name=member.name)


def cmd_members(ctx, args) -> str:
    return render_members(ctx.members.list_members(), ctx.t)
