"""Per-key sliding-window rate limiting."""

from __future__ import annotations

import time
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
        self._windows: dict[Hashable, SlidingWindow] = {}
        self._last_sweep = clock()
        self.allowed = 0
        self.denied = 0

    def allow(self, key: Hashable) -> bool:
        """Record a request for ``key``; True if it is within the limit."""
        now = self._clock()
        if now - self._last_sweep >= self.window:
            self._sweep(now)
        window = self._windows.get(key)
        if window is None:
            window = self._windows[key] = SlidingWindow(self.window)
        if window.count(now) >= self.limit:
            self.denied += 1
            return False
        window.add(now)
        self.allowed += 1
        return True

    def remaining(self, key: Hashable) -> int:
        """How many more requests ``key`` may make right now."""
        window = self._windows.get(key)
        if window is None:
            return self.limit
        return max(0, self.limit - window.count(self._clock()))

    def retry_after(self, key: Hashable) -> float:
        """Seconds until ``key`` may make another request (0.0 if it may now)."""
        window = self._windows.get(key)
        if window is None:
            return 0.0
        now = self._clock()
        if window.count(now) < self.limit:
            return 0.0
        return window.oldest() + self.window - now

    def reset(self, key: Hashable) -> None:
        """Forget everything about ``key``."""
        self._windows.pop(key, None)

    def cleanup(self) -> int:
        """Drop the state of keys with no request inside the window; return how many."""
        return self._sweep(self._clock())

    def _sweep(self, now: float) -> int:
        self._last_sweep = now
        idle = [key for key, window in self._windows.items() if window.count(now) == 0]
        for key in idle:
            del self._windows[key]
        return len(idle)

    def tracked_keys(self) -> set[Hashable]:
        """Keys the limiter currently holds state for (exported as a metrics gauge)."""
        return set(self._windows)
