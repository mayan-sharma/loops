# Rate limiter: clients locked out too long, and memory grows forever

We put `throttle.RateLimiter` in front of the public API last month and have three related
problems.

**1. Requests exactly `window` seconds old still count.** A client limited to 2 requests per 10
seconds that sent 2 requests at `t=0` is still refused at `t=10`, and the `Retry-After` we send
(from `retry_after()`) points at a moment when it is still refused. The intended rule: a request
made at time `t` counts against its key while `now - t < window`, and stops counting once
`now - t >= window`. This rule must hold everywhere: `allow()`, `remaining()`, `retry_after()`, the
new `cleanup()` below, and `SlidingWindow.count()` / `SlidingWindow.prune()` (a timestamp `t` is
inside a window of `length` seconds while `now - t < length`).

```python
clock = FakeClock()                  # any callable returning the current time
limiter = RateLimiter(2, 10, clock=clock)
limiter.allow("k"); limiter.allow("k")   # True, True at t=0
clock.now = 9.5;  limiter.allow("k")     # False
clock.now = 10;   limiter.allow("k")     # should be True (currently False)
```

**2. Denied requests extend the lockout.** A client that keeps polling while it is limited never
gets back in, because every refused request is recorded as if it had been served. Only allowed
requests may be recorded. A denied request must not count towards the limit and must not change
`remaining()` or `retry_after()`; it still increments the `denied` counter (and an allowed one
`allowed`, as today).

`retry_after(key)` must return `0.0` when a request for `key` would be allowed right now, and
otherwise the number of seconds until the oldest request that still counts stops counting, i.e.
`oldest + window - now`. Calling `allow(key)` exactly `retry_after(key)` seconds later must succeed.

**3. State for idle keys is never freed.** Every API token that ever made a request stays in the
limiter forever; `tracked_keys()` (our memory gauge) only ever goes up. Please fix it like this:

- `remaining(key)` and `retry_after(key)` must not create state for a key. For a key with no state
  they return `limit` and `0.0`.
- Add `RateLimiter.cleanup() -> int`. It drops the state of every key that has no request that
  still counts (all of its requests have `now - t >= window`) and returns how many keys it dropped.
  Keys that still have counting requests are kept unchanged.
- Sweep automatically: the limiter remembers when it last swept, starting with the clock's time
  when the limiter is constructed. When `allow()` is called at a time `now` with
  `now - last_sweep >= window`, it first runs `cleanup()` and then handles the request as usual.
  Every `cleanup()` run, automatic or called directly, sets the last sweep time to `now`.
- `tracked_keys()` keeps returning the set of keys the limiter currently holds state for.

The public API (`allow`, `remaining`, `retry_after`, `reset`, `tracked_keys`, the counters, and the
`rate_limited` decorator with its `RateLimited` exception) should otherwise behave as it does now.
