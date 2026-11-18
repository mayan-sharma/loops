"""Enumerations used by the models: ticket status and priority, user roles."""

from __future__ import annotations

from enum import StrEnum

from deskq.errors import ValidationError


class Status(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING = "waiting"
    CLOSED = "closed"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ")


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"

    @property
    def rank(self) -> int:
        return list(Priority).index(self)


class Role(StrEnum):
    VIEWER = "viewer"
    AGENT = "agent"
    ADMIN = "admin"


def parse_status(text: str) -> Status:
    try:
        return Status(text.strip().lower().replace(" ", "_"))
    except ValueError:
        choices = ", ".join(s.value for s in Status)
        raise ValidationError(f"unknown status {text!r} (choose from {choices})") from None


def parse_priority(text: str) -> Priority:
    try:
        return Priority(text.strip().lower())
    except ValueError:
        choices = ", ".join(p.value for p in Priority)
        raise ValidationError(f"unknown priority {text!r} (choose from {choices})") from None


def parse_role(text: str) -> Role:
    try:
        return Role(text.strip().lower())
    except ValueError:
        choices = ", ".join(r.value for r in Role)
        raise ValidationError(f"unknown role {text!r} (choose from {choices})") from None
