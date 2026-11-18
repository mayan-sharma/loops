"""Comment commands: comment, comments."""

from __future__ import annotations

from deskq.cli.commands.common import add_ticket_argument
from deskq.formatters import format_comment_list


def register(sub) -> None:
    p = sub.add_parser("comment", help="add a comment to a ticket")
    add_ticket_argument(p)
    p.add_argument("body")
    p.add_argument("--internal", action="store_true", help="note for the support team only")
    p.set_defaults(handler=cmd_comment)

    p = sub.add_parser("comments", help="list a ticket's comments")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_comments)


def cmd_comment(ctx, actor, args) -> str:
    comment = ctx.comments.add(actor, args.ticket, args.body, internal=args.internal)
    kind = "internal note" if comment.internal else "comment"
    return f"Added {kind} to #{comment.ticket_id}"


def cmd_comments(ctx, actor, args) -> str:
    return format_comment_list(ctx.comments.list(actor, args.ticket))
