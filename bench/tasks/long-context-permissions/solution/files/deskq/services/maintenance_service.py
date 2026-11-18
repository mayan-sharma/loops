"""Housekeeping jobs run by the support leads."""

from __future__ import annotations

import datetime as dt

from deskq.errors import ValidationError
from deskq.models.enums import Status
from deskq.models.ticket import Ticket
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import TicketRepository
from deskq.services.audit import AuditLog
from deskq.utils.clock import Clock

STALE_RESOLUTION = "closed automatically: no reply from the customer"


class MaintenanceService:
    def __init__(self, tickets: TicketRepository, audit: AuditLog, clock: Clock) -> None:
        self.tickets = tickets
        self.audit = audit
        self.clock = clock

    def stale(self, days: int) -> list[Ticket]:
        """Tickets waiting for the customer with no update for ``days`` days or more."""
        cutoff = self.clock.now() - dt.timedelta(days=days)
        return [t for t in self.tickets.all() if t.status is Status.WAITING and t.updated_at <= cutoff]

    def close_stale(self, actor: User, days: int, dry_run: bool = False) -> list[Ticket]:
        """Close every stale waiting ticket; returns the tickets closed (or that would be)."""
        require(actor, "close")
        if days < 1:
            raise ValidationError("days must be at least 1")
        stale = self.stale(days)
        if dry_run:
            return stale
        now = self.clock.now()
        for ticket in stale:
            ticket.status = Status.CLOSED
            ticket.closed_at = now
            ticket.updated_at = now
            ticket.resolution = STALE_RESOLUTION
            self.tickets.save(ticket)
            self.audit.record(actor, "close", ticket.id, STALE_RESOLUTION)
        return stale
