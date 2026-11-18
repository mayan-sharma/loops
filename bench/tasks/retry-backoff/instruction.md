# Retry `track()` with exponential backoff

The carrier's tracking endpoint regularly answers 503 for a few seconds and occasionally drops
connections, and every caller of `ParcelClient.track()` has grown its own retry loop. Let's do
it once, in the package.

## 1. A reusable `retry` decorator

Add a module `parcelapi/backoff.py` with:

```python
def retry(*, attempts=3, base_delay=0.5, factor=2.0, max_delay=30.0, jitter=False,
          retry_on=(Exception,), sleep=time.sleep, rng=None): ...
```

`retry(...)` returns a decorator. The decorated function behaves like the original (same
arguments, same return value, `functools.wraps` metadata such as `__name__` and `__doc__`), except
that it is called up to `attempts` times in total:

- If a call returns, its value is returned immediately.
- If a call raises an exception that is an instance of one of the types in the `retry_on` tuple
  (subclasses included) and attempts remain, the decorator sleeps and calls the function again
  with the same arguments.
- If a call raises an exception that is not covered by `retry_on`, it propagates immediately: no
  sleep, no further attempts.
- If the last attempt raises a `retry_on` exception, that exception (the same object) is raised.

Delays: before attempt number `n + 1` (so `n = 1` is the delay after the first failure), the delay
is `min(max_delay, base_delay * factor ** (n - 1))` seconds. With the defaults that is 0.5, 1.0,
2.0, 4.0, ... capped at 30. If `jitter` is true ("full jitter"), the delay actually used is
`rng.uniform(0, d)`, where `d` is the capped delay from the formula: exactly one `rng.uniform` call
per sleep, made in order. `rng` is a `random.Random` instance; when it is `None` the decorator uses
its own `random.Random()`.

`sleep` is called exactly once between consecutive attempts, with the delay as its only argument
(even when the delay is 0). It is never called before the first attempt or after the last one, so
`n` failed attempts followed by a success means exactly `n` sleep calls, with the delays for
`n = 1, 2, ...` in that order.

`retry(...)` raises `ValueError` immediately (when `retry(...)` itself is called) if `attempts` is
less than 1, `base_delay` or `max_delay` is negative, or `factor` is less than 1.

## 2. Use it in `ParcelClient.track()`

- `ParcelClient.__init__` gains two keyword-only parameters: `ParcelClient(transport, *,
  sleep=time.sleep, rng=None)`. When `rng` is `None` the client creates its own `random.Random()`.
- `track()` makes up to **4** attempts, retrying on `TransientError` (429/502/503/504 responses)
  and `ConnectionFailed`, with `base_delay=0.5`, `factor=2.0`, `max_delay=4.0` and full jitter,
  using the client's `sleep` and `rng`. Each attempt sends a new request. `NotFoundError` and other
  `ApiError`s are not retried.
- `get_shipment()` and `create_shipment()` keep their current behaviour and are never retried
  (`create_shipment` is not idempotent, so retrying it could book a parcel twice).
