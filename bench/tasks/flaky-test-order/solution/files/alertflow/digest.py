"""Digests: a batch of events summarised in one line."""

from __future__ import annotations

from collections import Counter

from .events import Event
from .severity import LEVELS, rank


class Digest:
    def __init__(self, title, events=None):
        self.title = title
        self.events = list(events) if events is not None else []

    def add(self, event: Event) -> None:
        self.events.append(event)

    def __len__(self) -> int:
        return len(self.events)

    def worst(self) -> str | None:
        if not self.events:
            return None
        return max((e.severity for e in self.events), key=rank)

    def summary(self) -> str:
        """``"<title>: N alerts (a critical, b error, ...)"``, most severe first."""
        if not self.events:
            return f"{self.title}: no alerts"
        counts = Counter(e.severity for e in self.events)
        parts = [f"{counts[level]} {level}" for level in reversed(LEVELS) if counts[level]]
        noun = "alert" if len(self.events) == 1 else "alerts"
        return f"{self.title}: {len(self.events)} {noun} ({', '.join(parts)})"
