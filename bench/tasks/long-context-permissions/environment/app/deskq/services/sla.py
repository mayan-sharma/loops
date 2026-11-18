"""Service-level targets: how soon a ticket should be resolved, by priority."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from deskq.models.enums import Priority
from deskq.models.ticket import Ticket

RESOLUTION_TARGET: dict[Priority, dt.timedelta] = {
    Priority.URGENT: dt.timedelta(hours=8),
    Priority.HIGH: dt.timedelta(days=2),
    Priority.NORMAL: dt.timedelta(days=5),
    Priority.LOW: dt.timedelta(days=14),
}


@dataclass(frozen=True)
class SlaStatus:
    due: dt.datetime
    breached: bool
    remaining: dt.timedelta


def due_at(ticket: Ticket) -> dt.datetime:
    return ticket.created_at + RESOLUTION_TARGET[ticket.priority]


def sla_status(ticket: Ticket, now: dt.datetime) -> SlaStatus:
    """Closed tickets are judged at their closing time, active ones at ``now``."""
    due = due_at(ticket)
    reference = ticket.closed_at if ticket.closed_at else now
    return SlaStatus(due=due, breached=reference > due, remaining=due - reference)


def breached(tickets: list[Ticket], now: dt.datetime) -> list[Ticket]:
    return [t for t in tickets if not t.is_closed and sla_status(t, now).breached]
