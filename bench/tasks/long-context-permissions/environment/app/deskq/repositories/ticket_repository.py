"""Tickets, stored in ``tickets.json``."""

from __future__ import annotations

from pathlib import Path

from deskq.errors import NotFoundError
from deskq.models.ticket import Ticket
from deskq.repositories.json_store import JsonStore


class TicketRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / "tickets.json", "tickets")

    def all(self) -> list[Ticket]:
        tickets = [Ticket.from_dict(record) for record in self.store.load()]
        return sorted(tickets, key=lambda t: t.id)

    def find(self, ticket_id: int) -> Ticket | None:
        return next((t for t in self.all() if t.id == ticket_id), None)

    def get(self, ticket_id: int) -> Ticket:
        ticket = self.find(ticket_id)
        if ticket is None:
            raise NotFoundError(f"no ticket #{ticket_id}")
        return ticket

    def next_id(self) -> int:
        return max((t.id for t in self.all()), default=0) + 1

    def add(self, ticket: Ticket) -> Ticket:
        tickets = self.all()
        tickets.append(ticket)
        self._save(tickets)
        return ticket

    def save(self, ticket: Ticket) -> Ticket:
        tickets = self.all()
        for index, existing in enumerate(tickets):
            if existing.id == ticket.id:
                tickets[index] = ticket
                self._save(tickets)
                return ticket
        raise NotFoundError(f"no ticket #{ticket.id}")

    def delete(self, ticket_id: int) -> None:
        tickets = self.all()
        remaining = [t for t in tickets if t.id != ticket_id]
        if len(remaining) == len(tickets):
            raise NotFoundError(f"no ticket #{ticket_id}")
        self._save(remaining)

    def _save(self, tickets: list[Ticket]) -> None:
        self.store.save([t.to_dict() for t in sorted(tickets, key=lambda t: t.id)])
