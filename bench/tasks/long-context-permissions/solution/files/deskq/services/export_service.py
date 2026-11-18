"""Exporting tickets for spreadsheets and other tools."""

from __future__ import annotations

import csv
import io
import json

from deskq.errors import ValidationError
from deskq.models.ticket import Ticket
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import CommentRepository, TicketRepository
from deskq.services.sla import sla_status
from deskq.utils.clock import Clock, format_timestamp

CSV_FIELDS = ["id", "title", "status", "priority", "reporter", "assignee", "tags",
              "created_at", "closed_at", "comments", "sla_breached"]
FORMATS = ("csv", "json")


class ExportService:
    def __init__(self, tickets: TicketRepository, comments: CommentRepository, clock: Clock) -> None:
        self.tickets = tickets
        self.comments = comments
        self.clock = clock

    def rows(self, include_closed: bool = True) -> list[dict]:
        now = self.clock.now()
        counts: dict[int, int] = {}
        for comment in self.comments.all():
            counts[comment.ticket_id] = counts.get(comment.ticket_id, 0) + 1
        return [self._row(t, counts.get(t.id, 0), now) for t in self.tickets.all()
                if include_closed or not t.is_closed]

    @staticmethod
    def _row(ticket: Ticket, comments: int, now) -> dict:
        return {
            "id": ticket.id,
            "title": ticket.title,
            "status": ticket.status.value,
            "priority": ticket.priority.value,
            "reporter": ticket.reporter,
            "assignee": ticket.assignee or "",
            "tags": " ".join(ticket.tags),
            "created_at": format_timestamp(ticket.created_at),
            "closed_at": format_timestamp(ticket.closed_at) if ticket.closed_at else "",
            "comments": comments,
            "sla_breached": sla_status(ticket, now).breached,
        }

    def export(self, actor: User, fmt: str = "csv", include_closed: bool = True) -> str:
        require(actor, "view")
        if fmt not in FORMATS:
            raise ValidationError(f"unknown export format {fmt!r} (choose from {', '.join(FORMATS)})")
        rows = self.rows(include_closed)
        if fmt == "json":
            return json.dumps(rows, indent=2, ensure_ascii=False)
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "sla_breached": "yes" if row["sla_breached"] else "no"})
        return buffer.getvalue().rstrip("\n")
