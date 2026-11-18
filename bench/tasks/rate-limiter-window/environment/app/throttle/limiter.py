"""Per-key sliding-window rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Callable, Hashable

from .window import SlidingWindow


class RateLimiter:
    """Allow at most ``limit`` requests per key in any ``window`` seconds.

    ``clock`` returns the current time in seconds and is injectable for tests.
    """

    def __init__(
        self,
        limit: int,
        window: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if window <= 0:
            raise ValueError("window must be positive")
        self.limit = limit
        self.window = window
        self._clock = clock
        self._windows: defaultdict[Hashable, SlidingWindow] = defaultdict(
            lambda: SlidingWindow(window)
        )
        self.allowed = 0
        self.denied = 0

    def allow(self, key: Hashable) -> bool:
        """Record a request for ``key``; True if it is within the limit."""
        now = self._clock()
        window = self._windows[key]
        window.add(now)
        if window.count(now) > self.limit:
            self.denied += 1
            return False
        self.allowed += 1
        return True

    def remaining(self, key: Hashable) -> int:
        """How many more requests ``key`` may make right now."""
        return max(0, self.limit - self._windows[key].count(self._clock()))

    def retry_after(self, key: Hashable) -> float:
        """Seconds until ``key`` may make another request (0.0 if it may now)."""
        now = self._clock()
        window = self._windows[key]
        if window.count(now) < self.limit:
            return 0.0
        return window.oldest() + self.window - now

    def reset(self, key: Hashable) -> None:
        """Forget everything about ``key``."""
        self._windows.pop(key, None)

    def tracked_keys(self) -> set[Hashable]:
        """Keys the limiter currently holds state for (exported as a metrics gauge)."""
        return set(self._windows)
