"""An in-memory LRU cache with optional per-entry time-to-live."""

from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Hashable, Iterator


@dataclass
class _Entry:
    value: Any
    expires_at: float | None  # None: never expires


class TTLCache:
    """Least-recently-used cache whose entries can also expire.

    ``capacity`` is the maximum number of entries. ``default_ttl`` (seconds) applies to
    ``set()`` calls that pass no ``ttl``; ``None`` means entries never expire. ``clock``
    returns the current time in seconds and is injectable for tests.

    ``set()`` and a successful ``get()`` make an entry the most recently used. When a new
    key is added to a full cache, the least recently used entry is evicted.
    """

    def __init__(
        self,
        capacity: int,
        default_ttl: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        if default_ttl is not None and default_ttl <= 0:
            raise ValueError("default_ttl must be positive")
        self.capacity = capacity
        self.default_ttl = default_ttl
        self._clock = clock
        self._data: OrderedDict[Hashable, _Entry] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    # -- helpers -----------------------------------------------------------------------

    @staticmethod
    def _expired(entry: _Entry, now: float) -> bool:
        return entry.expires_at is not None and now >= entry.expires_at

    def _expiry(self, ttl: float | None) -> float | None:
        if ttl is None:
            ttl = self.default_ttl
        if ttl is None:
            return None
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        return self._clock() + ttl

    # -- public API --------------------------------------------------------------------

    def get(self, key: Hashable, default: Any = None) -> Any:
        """Return the cached value, or ``default`` if missing or expired."""
        entry = self._data.get(key)
        if entry is None:
            self.misses += 1
            return default
        if self._expired(entry, self._clock()):
            del self._data[key]
            self.misses += 1
            return default
        self._data.move_to_end(key)
        self.hits += 1
        return entry.value

    def set(self, key: Hashable, value: Any, ttl: float | None = None) -> None:
        """Store ``value`` under ``key``; ``ttl`` overrides ``default_ttl``."""
        expires_at = self._expiry(ttl)
        if key in self._data:
            self._data[key] = _Entry(value, expires_at)
            self._data.move_to_end(key)
            return
        if len(self._data) >= self.capacity:
            # Expired entries go first; only then evict the least recently used live one.
            self.purge_expired()
        if len(self._data) >= self.capacity:
            self._data.popitem(last=False)
            self.evictions += 1
        self._data[key] = _Entry(value, expires_at)

    def delete(self, key: Hashable) -> bool:
        """Remove ``key``; return True if it was present."""
        return self._data.pop(key, None) is not None

    def purge_expired(self) -> int:
        """Drop every expired entry and return how many were dropped."""
        now = self._clock()
        dead = [key for key, entry in self._data.items() if self._expired(entry, now)]
        for key in dead:
            del self._data[key]
        return len(dead)

    def clear(self) -> None:
        self._data.clear()

    def keys(self) -> list[Hashable]:
        """Live keys, from least to most recently used."""
        now = self._clock()
        return [key for key, entry in self._data.items() if not self._expired(entry, now)]

    def __contains__(self, key: Hashable) -> bool:
        """True if ``key`` is present and live. Does not affect recency."""
        entry = self._data.get(key)
        return entry is not None and not self._expired(entry, self._clock())

    def __len__(self) -> int:
        """Number of live (unexpired) entries."""
        now = self._clock()
        return sum(1 for entry in self._data.values() if not self._expired(entry, now))

    def __iter__(self) -> Iterator[Hashable]:
        return iter(self.keys())

    def __repr__(self) -> str:
        return f"TTLCache(capacity={self.capacity}, size={len(self)})"
