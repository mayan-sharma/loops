"""Creating, reading, editing and moving tickets through the workflow."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from deskq.errors import ValidationError
from deskq.models.enums import Priority, Status, parse_priority
from deskq.models.ticket import Ticket, validate_title
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import CommentRepository, TicketRepository
from deskq.services.audit import AuditLog
from deskq.services.workflow import check_transition
from deskq.utils.clock import Clock
from deskq.utils.text import normalize_tags


@dataclass
class TicketFilter:
    status: Status | None = None
    priority: Priority | None = None
    assignee: str | None = None
    reporter: str | None = None
    tag: str | None = None
    include_closed: bool = False

    def matches(self, ticket: Ticket) -> bool:
        if self.status is not None:
            if ticket.status is not self.status:
                return False
        elif ticket.is_closed and not self.include_closed:
            return False
        if self.priority is not None and ticket.priority is not self.priority:
            return False
        if self.assignee is not None:
            wanted = None if self.assignee == "-" else self.assignee
            if ticket.assignee != wanted:
                return False
        if self.reporter is not None and ticket.reporter != self.reporter:
            return False
        if self.tag is not None and self.tag not in ticket.tags:
            return False
        return True


def sort_key(ticket: Ticket) -> tuple:
    """Most urgent first, then oldest first."""
    return (-ticket.priority.rank, ticket.created_at, ticket.id)


class TicketService:
    def __init__(self, tickets: TicketRepository, comments: CommentRepository,
                 audit: AuditLog, clock: Clock) -> None:
        self.tickets = tickets
        self.comments = comments
        self.audit = audit
        self.clock = clock

    # --- reading

    def get(self, actor: User, ticket_id: int) -> Ticket:
        require(actor, "view")
        return self.tickets.get(ticket_id)

    def list(self, actor: User, criteria: TicketFilter | None = None) -> list[Ticket]:
        require(actor, "view")
        criteria = criteria or TicketFilter()
        return sorted((t for t in self.tickets.all() if criteria.matches(t)), key=sort_key)

    # --- creating and editing

    def create(self, actor: User, title: str, description: str = "", priority: str = "normal",
               tags: Iterable[str] = ()) -> Ticket:
        require(actor, "create")
        now = self.clock.now()
        ticket = Ticket(
            id=self.tickets.next_id(),
            title=validate_title(title),
            description=description.strip(),
            priority=parse_priority(priority),
            reporter=actor.username,
            tags=normalize_tags(tags),
            created_at=now,
            updated_at=now,
        )
        self.tickets.add(ticket)
        self.audit.record(actor, "create", ticket.id)
        return ticket

    def update(self, actor: User, ticket_id: int, title: str | None = None,
               priority: str | None = None, add_tags: Iterable[str] = (),
               remove_tags: Iterable[str] = ()) -> Ticket:
        require(actor, "edit")
        add_tags, remove_tags = list(add_tags), list(remove_tags)
        if title is None and priority is None and not add_tags and not remove_tags:
            raise ValidationError("nothing to change")
        ticket = self.tickets.get(ticket_id)
        changes = []
        if title is not None:
            ticket.title = validate_title(title)
            changes.append("title")
        if priority is not None:
            ticket.priority = parse_priority(priority)
            changes.append("priority")
        if add_tags or remove_tags:
            removed = set(normalize_tags(remove_tags))
            ticket.tags = [t for t in normalize_tags([*ticket.tags, *add_tags]) if t not in removed]
            changes.append("tags")
        ticket.updated_at = self.clock.now()
        self.tickets.save(ticket)
        self.audit.record(actor, "update", ticket.id, ", ".join(changes))
        return ticket

    # --- workflow

    def _move(self, actor: User, ticket_id: int, target: Status, action: str) -> Ticket:
        ticket = self.tickets.get(ticket_id)
        check_transition(ticket, target)
        ticket.status = target
        ticket.updated_at = self.clock.now()
        self.tickets.save(ticket)
        self.audit.record(actor, action, ticket.id)
        return ticket

    def start(self, actor: User, ticket_id: int) -> Ticket:
        """Open or waiting -> in progress."""
        require(actor, "edit")
        return self._move(actor, ticket_id, Status.IN_PROGRESS, "start")

    def wait(self, actor: User, ticket_id: int) -> Ticket:
        """Mark a ticket as waiting for the customer."""
        require(actor, "edit")
        return self._move(actor, ticket_id, Status.WAITING, "wait")

    def close(self, actor: User, ticket_id: int, resolution: str | None = None) -> Ticket:
        require(actor, "close")
        ticket = self.tickets.get(ticket_id)
        check_transition(ticket, Status.CLOSED)
        now = self.clock.now()
        ticket.status = Status.CLOSED
        ticket.closed_at = now
        ticket.updated_at = now
        ticket.resolution = resolution.strip() if resolution and resolution.strip() else None
        self.tickets.save(ticket)
        self.audit.record(actor, "close", ticket.id, ticket.resolution)
        return ticket

    def reopen(self, actor: User, ticket_id: int) -> Ticket:
        require(actor, "reopen")
        ticket = self.tickets.get(ticket_id)
        check_transition(ticket, Status.OPEN)
        ticket.status = Status.OPEN
        ticket.closed_at = None
        ticket.resolution = None
        ticket.updated_at = self.clock.now()
        self.tickets.save(ticket)
        self.audit.record(actor, "reopen", ticket.id)
        return ticket

    def delete(self, actor: User, ticket_id: int) -> None:
        """Remove a ticket and its comments for good."""
        require(actor, "delete")
        self.tickets.get(ticket_id)
        self.comments.delete_for_ticket(ticket_id)
        self.tickets.delete(ticket_id)
        self.audit.record(actor, "delete", ticket_id)
