"""The timestamps of one key's recent requests."""

from __future__ import annotations

from collections import deque


class SlidingWindow:
    """Request timestamps (oldest first) that are still inside a window of ``length`` seconds."""

    def __init__(self, length: float) -> None:
        self.length = length
        self._stamps: deque[float] = deque()

    def prune(self, now: float) -> None:
        """Forget requests that have aged out of the window."""
        while self._stamps and now - self._stamps[0] >= self.length:
            self._stamps.popleft()

    def count(self, now: float) -> int:
        """Number of requests inside the window at time ``now``."""
        self.prune(now)
        return len(self._stamps)

    def add(self, stamp: float) -> None:
        self._stamps.append(stamp)

    def oldest(self) -> float | None:
        return self._stamps[0] if self._stamps else None

    def __len__(self) -> int:
        return len(self._stamps)
