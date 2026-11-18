"""Which status changes a ticket may go through."""

from __future__ import annotations

from deskq.errors import TransitionError
from deskq.models.enums import Status
from deskq.models.ticket import Ticket

ALLOWED: dict[Status, frozenset[Status]] = {
    Status.OPEN: frozenset({Status.IN_PROGRESS, Status.WAITING, Status.CLOSED}),
    Status.IN_PROGRESS: frozenset({Status.WAITING, Status.CLOSED}),
    Status.WAITING: frozenset({Status.IN_PROGRESS, Status.CLOSED}),
    Status.CLOSED: frozenset({Status.OPEN}),
}


def check_transition(ticket: Ticket, target: Status) -> None:
    """Raise TransitionError unless ``ticket`` may move to ``target``."""
    if ticket.status is target:
        raise TransitionError(f"ticket {ticket.ref} is already {target.label}")
    if target not in ALLOWED[ticket.status]:
        raise TransitionError(
            f"ticket {ticket.ref} cannot go from {ticket.status.label} to {target.label}"
        )


def is_active(status: Status) -> bool:
    """Open, in progress or waiting: anything not closed."""
    return status is not Status.CLOSED
