"""Full-text search over tickets and their comments."""

from __future__ import annotations

from dataclasses import dataclass

from deskq.errors import ValidationError
from deskq.models.ticket import Ticket
from deskq.models.user import User
from deskq.policies import require
from deskq.repositories import CommentRepository, TicketRepository
from deskq.services.ticket_service import sort_key
from deskq.utils.text import words


@dataclass
class SearchHit:
    ticket: Ticket
    score: int


class SearchService:
    def __init__(self, tickets: TicketRepository, comments: CommentRepository) -> None:
        self.tickets = tickets
        self.comments = comments

    def search(self, actor: User, query: str, include_closed: bool = True) -> list[SearchHit]:
        """Tickets containing every word of ``query`` (title, description or comments).

        Score: 3 per title match, 2 per description match, 1 per comment match.
        Best score first, then the usual ticket order.
        """
        require(actor, "view")
        terms = words(query)
        if not terms:
            raise ValidationError("search query is empty")
        comments_by_ticket: dict[int, list[str]] = {}
        for comment in self.comments.all():
            comments_by_ticket.setdefault(comment.ticket_id, []).extend(words(comment.body))
        hits = []
        for ticket in self.tickets.all():
            if ticket.is_closed and not include_closed:
                continue
            title, description = words(ticket.title), words(ticket.description)
            notes = comments_by_ticket.get(ticket.id, [])
            if not all(t in title or t in description or t in notes for t in terms):
                continue
            score = sum(3 * title.count(t) + 2 * description.count(t) + notes.count(t) for t in terms)
            hits.append(SearchHit(ticket, score))
        hits.sort(key=lambda h: (-h.score, *sort_key(h.ticket)))
        return hits
