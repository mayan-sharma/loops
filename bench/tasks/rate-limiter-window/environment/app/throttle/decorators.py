"""Guard a function with a RateLimiter."""

from __future__ import annotations

import functools
from typing import Any, Callable, Hashable

from .limiter import RateLimiter


class RateLimited(Exception):
    """Raised instead of calling the function when the caller is over the limit."""

    def __init__(self, key: Hashable, retry_after: float) -> None:
        super().__init__(f"rate limit exceeded for {key!r}; retry in {retry_after:g}s")
        self.key = key
        self.retry_after = retry_after


def rate_limited(limiter: RateLimiter, key: Callable[..., Hashable]):
    """Decorator: ``key(*args, **kwargs)`` picks the bucket for each call."""

    def decorate(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            k = key(*args, **kwargs)
            if not limiter.allow(k):
                raise RateLimited(k, limiter.retry_after(k))
            return func(*args, **kwargs)

        return wrapper

    return decorate
