"""The event store."""

from collections.abc import Iterator

from .cursor import decode_cursor, encode_cursor
from .models import Event, Page

MAX_LIMIT = 100


class EventStore:
    def __init__(self) -> None:
        self._events: dict[int, Event] = {}

    def add(self, event: Event) -> None:
        if isinstance(event.id, bool) or not isinstance(event.id, int) or event.id < 1:
            raise ValueError(f"event id must be a positive int: {event.id!r}")
        if isinstance(event.created_at, bool) or not isinstance(event.created_at, int):
            raise ValueError(f"created_at must be an int: {event.created_at!r}")
        if event.created_at < 0:
            raise ValueError(f"created_at must not be negative: {event.created_at!r}")
        if event.id in self._events:
            raise ValueError(f"duplicate event id {event.id}")
        self._events[event.id] = event

    def get(self, event_id: int) -> Event:
        return self._events[event_id]

    def delete(self, event_id: int) -> None:
        del self._events[event_id]

    def __len__(self) -> int:
        return len(self._events)

    def _ordered(self) -> list[Event]:
        return sorted(self._events.values(), key=lambda e: e.created_at)

    def list_page(self, limit: int = 20, after: str | None = None,
                  before: str | None = None) -> Page:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
        if after is not None and before is not None:
            raise ValueError("pass either after or before, not both")
        events = self._ordered()
        if after is not None:
            ts = decode_cursor(after)
            candidates = [e for e in events if e.created_at > ts]
            items = candidates[:limit]
            has_next = len(candidates) > limit
            has_prev = len(candidates) < len(events)
        elif before is not None:
            ts = decode_cursor(before)
            candidates = [e for e in events if e.created_at < ts]
            items = candidates[:limit]
            has_prev = False
            has_next = len(candidates) < len(events)
        else:
            items = events[:limit]
            has_next = len(events) > limit
            has_prev = False
        if not items:
            return Page([], None, None)
        return Page(
            items=items,
            next_cursor=encode_cursor(items[-1]) if has_next else None,
            prev_cursor=encode_cursor(items[0]) if has_prev else None,
        )

    def iter_all(self, page_size: int = 50) -> Iterator[Event]:
        """Every event, oldest first, fetched page by page."""
        page = self.list_page(limit=page_size)
        while True:
            yield from page.items
            if page.next_cursor is None:
                return
            page = self.list_page(limit=page_size, after=page.next_cursor)
