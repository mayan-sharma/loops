"""Rendering tickets and comments for the terminal."""

from __future__ import annotations

import datetime as dt

from deskq.formatters.dates import age, short_datetime
from deskq.formatters.table import Column, render_table
from deskq.models.comment import Comment
from deskq.models.ticket import Ticket
from deskq.services.search_service import SearchHit
from deskq.services.sla import sla_status

LIST_COLUMNS = [
    Column("ID", 5, ">"),
    Column("Status", 11),
    Column("Priority", 8),
    Column("Assignee", 10),
    Column("Age", 4, ">"),
    Column("Title", 40),
]


def ticket_row(ticket: Ticket, now: dt.datetime) -> list[str]:
    return [
        ticket.ref,
        ticket.status.label,
        ticket.priority.value,
        ticket.assignee or "-",
        age(ticket.created_at, now),
        ticket.title,
    ]


def format_ticket_list(tickets: list[Ticket], now: dt.datetime) -> str:
    if not tickets:
        return "No tickets."
    return render_table(LIST_COLUMNS, [ticket_row(t, now) for t in tickets])


def format_search_results(hits: list[SearchHit], now: dt.datetime) -> str:
    if not hits:
        return "No matching tickets."
    columns = [Column("Score", 5, ">"), *LIST_COLUMNS]
    return render_table(columns, [[str(h.score), *ticket_row(h.ticket, now)] for h in hits])


def format_ticket_detail(ticket: Ticket, comments: list[Comment], now: dt.datetime) -> str:
    sla = sla_status(ticket, now)
    lines = [
        f"{ticket.ref} {ticket.title}",
        f"Status:   {ticket.status.label}",
        f"Priority: {ticket.priority.value}",
        f"Reporter: {ticket.reporter}",
        f"Assignee: {ticket.assignee or '-'}",
        f"Tags:     {', '.join(ticket.tags) if ticket.tags else '-'}",
        f"Created:  {short_datetime(ticket.created_at)}",
        f"Updated:  {short_datetime(ticket.updated_at)}",
        f"Due:      {short_datetime(sla.due)}{' (overdue)' if sla.breached else ''}",
    ]
    if ticket.closed_at:
        lines.append(f"Closed:   {short_datetime(ticket.closed_at)}")
    if ticket.resolution:
        lines.append(f"Resolution: {ticket.resolution}")
    if ticket.description:
        lines += ["", ticket.description]
    if comments:
        lines += ["", f"Comments ({len(comments)}):"]
        lines += [format_comment(c) for c in comments]
    return "\n".join(lines)


def format_comment(comment: Comment) -> str:
    marker = " [internal]" if comment.internal else ""
    return f"- {short_datetime(comment.created_at)} {comment.author}{marker}: {comment.body}"


def format_comment_list(comments: list[Comment]) -> str:
    if not comments:
        return "No comments."
    return "\n".join(format_comment(c) for c in comments)
