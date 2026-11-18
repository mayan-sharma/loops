"""Memoize function results in a TTLCache."""

from __future__ import annotations

import functools
from typing import Any, Callable

from .cache import TTLCache

_MISSING = object()


def make_key(fn: Callable, args: tuple, kwargs: dict) -> tuple:
    return (fn.__module__, fn.__qualname__, args, tuple(sorted(kwargs.items())))


def memoize(cache: TTLCache, ttl: float | None = None, key: Callable[..., Any] | None = None):
    """Cache ``fn``'s results in ``cache``.

    ``ttl`` is passed to ``cache.set``; ``key(*args, **kwargs)`` overrides the cache key.
    The wrapped function gets ``.cache`` and ``.invalidate(*args, **kwargs)``.
    """

    def decorate(fn: Callable) -> Callable:
        def cache_key(args: tuple, kwargs: dict) -> Any:
            return key(*args, **kwargs) if key is not None else make_key(fn, args, kwargs)

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            k = cache_key(args, kwargs)
            value = cache.get(k, _MISSING)
            if value is _MISSING:
                value = fn(*args, **kwargs)
                cache.set(k, value, ttl=ttl)
            return value

        def invalidate(*args, **kwargs) -> bool:
            return cache.delete(cache_key(args, kwargs))

        wrapper.cache = cache
        wrapper.invalidate = invalidate
        return wrapper

    return decorate
