# ttlcache

An in-memory least-recently-used cache where every entry can also have a time-to-live,
used by the API gateway to cache upstream lookups.

```python
from ttlcache import TTLCache, memoize

cache = TTLCache(capacity=1000, default_ttl=30.0)
cache.set("user:1", {"name": "Ada"})
cache.set("token", "abc", ttl=5)
cache.get("user:1")          # {'name': 'Ada'}
cache.get("nope", "default") # 'default'

@memoize(cache, ttl=60)
def lookup(user_id): ...
```

- `TTLCache(capacity, default_ttl=None, clock=time.monotonic)`: `get`, `set`, `delete`,
  `purge_expired`, `clear`, `keys`, `in`, `len`, plus `hits` / `misses` / `evictions` counters.
- `memoize(cache, ttl=None, key=None)`: decorator caching a function's results in a cache.

Pass a fake `clock` in tests instead of sleeping. Run the tests with `python -m pytest tests`.
