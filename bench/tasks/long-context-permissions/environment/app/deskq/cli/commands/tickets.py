"""Ticket commands: list, show, create, edit, start, wait, close, reopen, delete, search."""

from __future__ import annotations

from deskq.cli.commands.common import add_ticket_argument
from deskq.formatters import format_search_results, format_ticket_detail, format_ticket_list
from deskq.models.enums import parse_priority, parse_status
from deskq.services import TicketFilter


def register(sub) -> None:
    p = sub.add_parser("list", help="list tickets (active ones unless --all or --status)")
    p.add_argument("--status")
    p.add_argument("--priority")
    p.add_argument("--assignee", help="username, or - for unassigned")
    p.add_argument("--mine", action="store_true", help="tickets assigned to you")
    p.add_argument("--tag")
    p.add_argument("--all", action="store_true", help="include closed tickets")
    p.set_defaults(handler=cmd_list)

    p = sub.add_parser("show", help="show a ticket with its comments")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_show)

    p = sub.add_parser("create", help="open a new ticket")
    p.add_argument("title")
    p.add_argument("--description", default="")
    p.add_argument("--priority", default="normal")
    p.add_argument("--tag", action="append", default=[])
    p.set_defaults(handler=cmd_create)

    p = sub.add_parser("edit", help="change a ticket's title, priority or tags")
    add_ticket_argument(p)
    p.add_argument("--title")
    p.add_argument("--priority")
    p.add_argument("--add-tag", action="append", default=[])
    p.add_argument("--remove-tag", action="append", default=[])
    p.set_defaults(handler=cmd_edit)

    p = sub.add_parser("start", help="mark a ticket as in progress")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_start)

    p = sub.add_parser("wait", help="mark a ticket as waiting for the customer")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_wait)

    p = sub.add_parser("close", help="close a ticket")
    add_ticket_argument(p)
    p.add_argument("--resolution")
    p.set_defaults(handler=cmd_close)

    p = sub.add_parser("reopen", help="reopen a closed ticket")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_reopen)

    p = sub.add_parser("delete", help="delete a ticket and its comments")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_delete)

    p = sub.add_parser("search", help="find tickets by words in title, description or comments")
    p.add_argument("query")
    p.add_argument("--open-only", action="store_true")
    p.set_defaults(handler=cmd_search)


def cmd_list(ctx, actor, args) -> str:
    criteria = TicketFilter(
        status=parse_status(args.status) if args.status else None,
        priority=parse_priority(args.priority) if args.priority else None,
        assignee=actor.username if args.mine else args.assignee,
        tag=args.tag,
        include_closed=args.all,
    )
    return format_ticket_list(ctx.tickets.list(actor, criteria), ctx.clock.now())


def cmd_show(ctx, actor, args) -> str:
    ticket = ctx.tickets.get(actor, args.ticket)
    return format_ticket_detail(ticket, ctx.comments.list(actor, ticket.id), ctx.clock.now())


def cmd_create(ctx, actor, args) -> str:
    ticket = ctx.tickets.create(actor, args.title, args.description, args.priority, args.tag)
    return f"Created {ticket.ref}: {ticket.title}"


def cmd_edit(ctx, actor, args) -> str:
    ticket = ctx.tickets.update(actor, args.ticket, title=args.title, priority=args.priority,
                                add_tags=args.add_tag, remove_tags=args.remove_tag)
    return f"Updated {ticket.ref}"


def cmd_start(ctx, actor, args) -> str:
    ticket = ctx.tickets.start(actor, args.ticket)
    return f"{ticket.ref} is now {ticket.status.label}"


def cmd_wait(ctx, actor, args) -> str:
    ticket = ctx.tickets.wait(actor, args.ticket)
    return f"{ticket.ref} is now {ticket.status.label}"


def cmd_close(ctx, actor, args) -> str:
    ticket = ctx.tickets.close(actor, args.ticket, args.resolution)
    return f"Closed {ticket.ref}"


def cmd_reopen(ctx, actor, args) -> str:
    ticket = ctx.tickets.reopen(actor, args.ticket)
    return f"Reopened {ticket.ref}"


def cmd_delete(ctx, actor, args) -> str:
    ctx.tickets.delete(actor, args.ticket)
    return f"Deleted #{args.ticket}"


def cmd_search(ctx, actor, args) -> str:
    hits = ctx.search.search(actor, args.query, include_closed=not args.open_only)
    return format_search_results(hits, ctx.clock.now())
