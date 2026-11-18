"""Tickets."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from deskq.errors import StorageError, ValidationError
from deskq.models.enums import Priority, Status, parse_priority, parse_status
from deskq.utils.clock import format_timestamp, parse_timestamp

MAX_TITLE = 120


def validate_title(title: str) -> str:
    title = " ".join(title.split())
    if not title:
        raise ValidationError("title must not be empty")
    if len(title) > MAX_TITLE:
        raise ValidationError(f"title is longer than {MAX_TITLE} characters")
    return title


@dataclass
class Ticket:
    id: int
    title: str
    reporter: str
    created_at: dt.datetime
    updated_at: dt.datetime
    description: str = ""
    status: Status = Status.OPEN
    priority: Priority = Priority.NORMAL
    assignee: str | None = None
    tags: list[str] = field(default_factory=list)
    closed_at: dt.datetime | None = None
    resolution: str | None = None

    @property
    def is_closed(self) -> bool:
        return self.status is Status.CLOSED

    @property
    def ref(self) -> str:
        return f"#{self.id}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "status": self.status.value,
            "priority": self.priority.value,
            "reporter": self.reporter,
            "assignee": self.assignee,
            "tags": list(self.tags),
            "created_at": format_timestamp(self.created_at),
            "updated_at": format_timestamp(self.updated_at),
            "closed_at": format_timestamp(self.closed_at) if self.closed_at else None,
            "resolution": self.resolution,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Ticket:
        try:
            return cls(
                id=int(data["id"]),
                title=data["title"],
                description=data.get("description", ""),
                status=parse_status(data.get("status", "open")),
                priority=parse_priority(data.get("priority", "normal")),
                reporter=data["reporter"],
                assignee=data.get("assignee"),
                tags=list(data.get("tags", [])),
                created_at=parse_timestamp(data["created_at"]),
                updated_at=parse_timestamp(data.get("updated_at", data["created_at"])),
                closed_at=parse_timestamp(data["closed_at"]) if data.get("closed_at") else None,
                resolution=data.get("resolution"),
            )
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            raise StorageError(f"bad ticket record {data!r}: {exc}") from None
