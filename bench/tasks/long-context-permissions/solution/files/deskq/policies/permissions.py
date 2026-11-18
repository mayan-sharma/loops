"""Role-based permissions (DESK-212).

Every service operation calls ``require(actor, action)`` before doing anything else.
"""

from __future__ import annotations

from deskq.errors import PermissionDenied
from deskq.models.enums import Role
from deskq.models.user import User

VIEW = "view"
CREATE = "create"
COMMENT = "comment"
EDIT = "edit"
ASSIGN = "assign"
CLOSE = "close"
REOPEN = "reopen"
DELETE = "delete"
MANAGE_USERS = "manage_users"

ACTIONS = (VIEW, CREATE, COMMENT, EDIT, ASSIGN, CLOSE, REOPEN, DELETE, MANAGE_USERS)

PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.VIEWER: frozenset({VIEW, CREATE}),
    Role.AGENT: frozenset({VIEW, CREATE, COMMENT, EDIT, ASSIGN, CLOSE}),
    Role.ADMIN: frozenset(ACTIONS),
}


def can(user: User, action: str) -> bool:
    return action in PERMISSIONS.get(user.role, frozenset())


def require(user: User, action: str) -> None:
    """Raise PermissionDenied unless ``user``'s role allows ``action``."""
    if not can(user, action):
        raise PermissionDenied(action, user.role.value)
