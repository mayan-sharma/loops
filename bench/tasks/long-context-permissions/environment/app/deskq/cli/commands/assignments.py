"""Assignment commands: assign, unassign, workload."""

from __future__ import annotations

from deskq.cli.commands.common import add_ticket_argument
from deskq.formatters import format_workload


def register(sub) -> None:
    p = sub.add_parser("assign", help="give a ticket to an agent or admin")
    add_ticket_argument(p)
    p.add_argument("username")
    p.set_defaults(handler=cmd_assign)

    p = sub.add_parser("unassign", help="take a ticket away from its assignee")
    add_ticket_argument(p)
    p.set_defaults(handler=cmd_unassign)

    p = sub.add_parser("workload", help="active tickets per assignee")
    p.set_defaults(handler=cmd_workload)


def cmd_assign(ctx, actor, args) -> str:
    ticket = ctx.assignments.assign(actor, args.ticket, args.username)
    return f"Assigned {ticket.ref} to {ticket.assignee}"


def cmd_unassign(ctx, actor, args) -> str:
    ticket = ctx.assignments.unassign(actor, args.ticket)
    return f"Unassigned {ticket.ref}"


def cmd_workload(ctx, actor, args) -> str:
    return format_workload(ctx.assignments.workload(actor))
