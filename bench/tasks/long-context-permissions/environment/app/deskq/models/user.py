"""Helpdesk users."""

from __future__ import annotations

import re
from dataclasses import dataclass

from deskq.errors import StorageError, ValidationError
from deskq.models.enums import Role, parse_role

USERNAME_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,31}$")


def validate_username(username: str) -> str:
    username = username.strip()
    if not USERNAME_RE.match(username):
        raise ValidationError(
            f"invalid username {username!r} (2-32 characters: lowercase letters, digits, '.', '_', '-')"
        )
    return username


@dataclass
class User:
    username: str
    display_name: str
    role: Role
    active: bool = True

    @property
    def can_be_assigned(self) -> bool:
        """Only active agents and admins can own tickets."""
        return self.active and self.role in (Role.AGENT, Role.ADMIN)

    def to_dict(self) -> dict:
        return {
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role.value,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, data: dict) -> User:
        try:
            return cls(
                username=data["username"],
                display_name=data.get("display_name") or data["username"],
                role=parse_role(data["role"]),
                active=bool(data.get("active", True)),
            )
        except (KeyError, TypeError, ValidationError) as exc:
            raise StorageError(f"bad user record {data!r}: {exc}") from None
