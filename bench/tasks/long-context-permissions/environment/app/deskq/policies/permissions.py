"""Role-based permissions.

Work in progress (DESK-212). The matrix below is the first draft from the kickoff
meeting and has not been reviewed; so far only ``TicketService.delete`` checks it.
"""

from __future__ import annotations

from deskq.models.enums import Role
from deskq.models.user import User

# Draft -- see DESK-212 before relying on this.
PERMISSIONS: dict[Role, set[str]] = {
    Role.VIEWER: {"view", "create"},
    Role.AGENT: {"view", "create", "comment", "assign", "close", "delete"},
    Role.ADMIN: {"view", "create", "comment", "assign", "close", "delete"},
}


class PermissionDenied(Exception):
    """Raised when a user's role does not allow an action."""

    def __init__(self, action: str, user: User) -> None:
        super().__init__(f"{user.username} is not allowed to {action}")
        self.action = action
        self.user = user


def can(user: User, action: str) -> bool:
    return action in PERMISSIONS.get(user.role, set())


def require(user: User, action: str) -> None:
    if not can(user, action):
        raise PermissionDenied(action, user)
