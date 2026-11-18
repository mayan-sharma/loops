"""Comments on tickets."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from deskq.errors import StorageError, ValidationError
from deskq.utils.clock import format_timestamp, parse_timestamp

MAX_BODY = 4000


def validate_body(body: str) -> str:
    body = body.strip()
    if not body:
        raise ValidationError("comment must not be empty")
    if len(body) > MAX_BODY:
        raise ValidationError(f"comment is longer than {MAX_BODY} characters")
    return body


@dataclass
class Comment:
    id: int
    ticket_id: int
    author: str
    body: str
    created_at: dt.datetime
    internal: bool = False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "ticket_id": self.ticket_id,
            "author": self.author,
            "body": self.body,
            "created_at": format_timestamp(self.created_at),
            "internal": self.internal,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Comment:
        try:
            return cls(
                id=int(data["id"]),
                ticket_id=int(data["ticket_id"]),
                author=data["author"],
                body=data["body"],
                created_at=parse_timestamp(data["created_at"]),
                internal=bool(data.get("internal", False)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"bad comment record {data!r}: {exc}") from None
