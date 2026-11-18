"""Recording who did what, for the audit trail."""

from __future__ import annotations

from deskq.models.user import User
from deskq.repositories.audit_repository import AuditRepository
from deskq.utils.clock import Clock, format_timestamp


class AuditLog:
    def __init__(self, repository: AuditRepository, clock: Clock) -> None:
        self.repository = repository
        self.clock = clock

    def record(self, actor: User, action: str, ticket_id: int | None = None,
               detail: str | None = None) -> dict:
        entry = {
            "at": format_timestamp(self.clock.now()),
            "actor": actor.username,
            "action": action,
        }
        if ticket_id is not None:
            entry["ticket"] = ticket_id
        if detail:
            entry["detail"] = detail
        self.repository.append(entry)
        return entry

    def entries(self, ticket_id: int | None = None) -> list[dict]:
        entries = self.repository.all()
        if ticket_id is None:
            return entries
        return [e for e in entries if e.get("ticket") == ticket_id]
