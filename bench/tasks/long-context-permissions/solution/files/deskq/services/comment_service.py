"""Comments on tickets."""

from __future__ import annotations

from deskq.errors import ValidationError
from deskq.models.comment import Comment, validate_body
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import CommentRepository, TicketRepository
from deskq.services.audit import AuditLog
from deskq.utils.clock import Clock


class CommentService:
    def __init__(self, tickets: TicketRepository, comments: CommentRepository,
                 audit: AuditLog, clock: Clock) -> None:
        self.tickets = tickets
        self.comments = comments
        self.audit = audit
        self.clock = clock

    def add(self, actor: User, ticket_id: int, body: str, internal: bool = False) -> Comment:
        """Comment on a ticket. Internal notes are for the support team only."""
        require(actor, "comment")
        ticket = self.tickets.get(ticket_id)
        if ticket.is_closed:
            raise ValidationError(f"ticket {ticket.ref} is closed; reopen it to comment")
        now = self.clock.now()
        comment = Comment(
            id=self.comments.next_id(),
            ticket_id=ticket.id,
            author=actor.username,
            body=validate_body(body),
            created_at=now,
            internal=internal,
        )
        self.comments.add(comment)
        ticket.updated_at = now
        self.tickets.save(ticket)
        self.audit.record(actor, "comment", ticket.id)
        return comment

    def list(self, actor: User, ticket_id: int) -> list[Comment]:
        require(actor, "view")
        self.tickets.get(ticket_id)
        return self.comments.for_ticket(ticket_id)
