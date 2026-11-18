# throttle

Per-key sliding-window rate limiting, used in front of the public API (one key per API token).

```python
from throttle import RateLimiter, RateLimited, rate_limited

limiter = RateLimiter(limit=100, window=60.0)   # 100 requests per key per minute
if not limiter.allow(token):
    return 429, {"Retry-After": limiter.retry_after(token)}

@rate_limited(limiter, key=lambda request: request.token)
def handle(request): ...
```

- `RateLimiter(limit, window, clock=time.monotonic)`: `allow(key)`, `remaining(key)`,
  `retry_after(key)`, `reset(key)`, `tracked_keys()`, and `allowed` / `denied` counters.
- `throttle.window.SlidingWindow`: the timestamps of one key's recent requests.
- `rate_limited(limiter, key)`: decorator that raises `RateLimited` (with `.retry_after`)
  instead of calling the function.

Pass a fake `clock` in tests instead of sleeping. Run the tests with `python -m pytest tests`.
