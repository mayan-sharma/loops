"""The todo item record."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date


@dataclass
class Item:
    id: int
    title: str
    done: bool = False
    created: str = ""
    completed: str | None = None

    def mark_done(self, when: date) -> None:
        self.done = True
        self.completed = when.isoformat()

    def completed_date(self) -> date | None:
        """The completion date as a ``date``, or None if not completed."""
        return date.fromisoformat(self.completed) if self.completed else None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Item":
        return cls(
            id=int(data["id"]),
            title=str(data["title"]),
            done=bool(data.get("done", False)),
            created=str(data.get("created", "")),
            completed=data.get("completed"),
        )
