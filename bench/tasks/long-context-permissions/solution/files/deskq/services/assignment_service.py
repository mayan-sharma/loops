"""Who owns which ticket."""

from __future__ import annotations

from collections import Counter

from deskq.errors import ValidationError
from deskq.models.ticket import Ticket
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import TicketRepository, UserRepository
from deskq.services.audit import AuditLog
from deskq.services.workflow import is_active
from deskq.utils.clock import Clock


class AssignmentService:
    def __init__(self, tickets: TicketRepository, users: UserRepository,
                 audit: AuditLog, clock: Clock) -> None:
        self.tickets = tickets
        self.users = users
        self.audit = audit
        self.clock = clock

    def assign(self, actor: User, ticket_id: int, username: str) -> Ticket:
        require(actor, "assign")
        ticket = self.tickets.get(ticket_id)
        if ticket.is_closed:
            raise ValidationError(f"ticket {ticket.ref} is closed")
        assignee = self.users.get(username)
        if not assignee.can_be_assigned:
            reason = "deactivated" if not assignee.active else f"a {assignee.role.value}"
            raise ValidationError(f"cannot assign to {username!r}: user is {reason}")
        ticket.assignee = assignee.username
        ticket.updated_at = self.clock.now()
        self.tickets.save(ticket)
        self.audit.record(actor, "assign", ticket.id, assignee.username)
        return ticket

    def unassign(self, actor: User, ticket_id: int) -> Ticket:
        require(actor, "assign")
        ticket = self.tickets.get(ticket_id)
        if ticket.assignee is None:
            raise ValidationError(f"ticket {ticket.ref} is not assigned")
        ticket.assignee = None
        ticket.updated_at = self.clock.now()
        self.tickets.save(ticket)
        self.audit.record(actor, "unassign", ticket.id)
        return ticket

    def workload(self, actor: User) -> list[tuple[str, int]]:
        """Active tickets per assignable user, busiest first ("-" = unassigned)."""
        require(actor, "view")
        counts = Counter(t.assignee or "-" for t in self.tickets.all() if is_active(t.status))
        for user in self.users.all():
            if user.can_be_assigned:
                counts.setdefault(user.username, 0)
        return sorted(counts.items(), key=lambda item: (-item[1], item[0]))
