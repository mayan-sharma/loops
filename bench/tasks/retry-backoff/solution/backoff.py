"""Retry a function with exponential backoff."""

from __future__ import annotations

import functools
import random
import time
from typing import Any, Callable


def retry(
    *,
    attempts: int = 3,
    base_delay: float = 0.5,
    factor: float = 2.0,
    max_delay: float = 30.0,
    jitter: bool = False,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
    sleep: Callable[[float], Any] = time.sleep,
    rng: random.Random | None = None,
):
    """Decorator: call the function up to ``attempts`` times, sleeping between failures.

    The delay after failure ``n`` (1-based) is ``min(max_delay, base_delay * factor ** (n - 1))``;
    with ``jitter`` it is ``rng.uniform(0, delay)`` instead.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    if base_delay < 0 or max_delay < 0:
        raise ValueError("delays must not be negative")
    if factor < 1:
        raise ValueError("factor must be at least 1")
    if rng is None:
        rng = random.Random()

    def delay_for(n: int) -> float:
        d = min(max_delay, base_delay * factor ** (n - 1))
        return rng.uniform(0, d) if jitter else d

    def decorate(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            for n in range(1, attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retry_on:
                    if n == attempts:
                        raise
                sleep(delay_for(n))
            raise AssertionError("unreachable")

        return wrapper

    return decorate
