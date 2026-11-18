from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    id: int
    actor: str
    action: str
    created_at: int  # Unix timestamp, whole seconds


@dataclass
class Page:
    items: list[Event]
    next_cursor: str | None
    prev_cursor: str | None
