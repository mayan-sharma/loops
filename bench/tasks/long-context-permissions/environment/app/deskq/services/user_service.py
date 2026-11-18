"""Managing helpdesk users."""

from __future__ import annotations

from deskq.errors import ValidationError
from deskq.models.enums import parse_role
from deskq.models.user import User, validate_username
from deskq.repositories import TicketRepository, UserRepository
from deskq.services.audit import AuditLog
from deskq.services.workflow import is_active


class UserService:
    def __init__(self, users: UserRepository, tickets: TicketRepository, audit: AuditLog) -> None:
        self.users = users
        self.tickets = tickets
        self.audit = audit

    def list(self, actor: User, include_inactive: bool = False) -> list[User]:
        return [u for u in self.users.all() if u.active or include_inactive]

    def add(self, actor: User, username: str, display_name: str, role: str) -> User:
        user = User(
            username=validate_username(username),
            display_name=" ".join(display_name.split()) or username,
            role=parse_role(role),
        )
        self.users.add(user)
        self.audit.record(actor, "user-add", detail=f"{user.username} ({user.role.value})")
        return user

    def set_role(self, actor: User, username: str, role: str) -> User:
        new_role = parse_role(role)
        user = self.users.get(username)
        if user.role is new_role:
            raise ValidationError(f"{username} is already {new_role.value}")
        user.role = new_role
        self.users.save(user)
        self.audit.record(actor, "set-role", detail=f"{username} -> {new_role.value}")
        return user

    def deactivate(self, actor: User, username: str) -> User:
        user = self.users.get(username)
        if not user.active:
            raise ValidationError(f"{username} is already deactivated")
        if user.username == actor.username:
            raise ValidationError("you cannot deactivate yourself")
        owned = [t for t in self.tickets.all() if t.assignee == username and is_active(t.status)]
        if owned:
            refs = ", ".join(t.ref for t in owned)
            raise ValidationError(f"{username} still owns {refs}; reassign them first")
        user.active = False
        self.users.save(user)
        self.audit.record(actor, "deactivate", detail=username)
        return user
