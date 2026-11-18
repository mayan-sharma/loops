"""Queue health summary."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from dataclasses import dataclass, field

from deskq.models.enums import Priority, Status
from deskq.models.ticket import Ticket
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import TicketRepository
from deskq.services.sla import breached
from deskq.services.workflow import is_active
from deskq.utils.clock import Clock


@dataclass
class Summary:
    generated_at: dt.datetime
    by_status: dict[Status, int] = field(default_factory=dict)
    by_priority: dict[Priority, int] = field(default_factory=dict)
    unassigned: int = 0
    oldest_active: Ticket | None = None
    closed_last_7_days: int = 0
    overdue: int = 0

    @property
    def active(self) -> int:
        return sum(n for status, n in self.by_status.items() if is_active(status))


class ReportService:
    def __init__(self, tickets: TicketRepository, clock: Clock) -> None:
        self.tickets = tickets
        self.clock = clock

    def summary(self, actor: User) -> Summary:
        require(actor, "view")
        now = self.clock.now()
        tickets = self.tickets.all()
        active = [t for t in tickets if is_active(t.status)]
        statuses = Counter(t.status for t in tickets)
        priorities = Counter(t.priority for t in active)
        week_ago = now - dt.timedelta(days=7)
        return Summary(
            generated_at=now,
            by_status={s: statuses.get(s, 0) for s in Status},
            by_priority={p: priorities.get(p, 0) for p in Priority},
            unassigned=sum(1 for t in active if t.assignee is None),
            oldest_active=min(active, key=lambda t: (t.created_at, t.id), default=None),
            closed_last_7_days=sum(1 for t in tickets if t.closed_at and t.closed_at >= week_ago),
            overdue=len(breached(active, now)),
        )
