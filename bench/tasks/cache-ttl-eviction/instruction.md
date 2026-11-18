# TTLCache evicts live entries while expired ones sit in the cache

We cache short-lived tokens (`ttl` of a few seconds) next to long-lived user records in one
`TTLCache`. Under load our hit rate collapsed, and debugging showed several related problems:

1. **Expired entries take up capacity.** When the cache is full and a new key is added, the
   least recently used entry is evicted even if it is still live and other entries have already
   expired. Repro:

   ```python
   clock = FakeClock()            # any callable returning the current time
   cache = TTLCache(2, clock=clock)
   cache.set("user:1", "ada")              # no ttl
   cache.set("token", "abc", ttl=5)
   clock.now = 6
   cache.set("user:2", "bob")
   cache.get("user:1")                     # None, but "token" was the one already dead
   ```

   Expected: expired entries are dropped before anything live is evicted. A live entry may only be
   evicted when the cache holds `capacity` live entries, and then it's the least recently used
   live one. Dropping expired entries is not an eviction: the `evictions` counter only counts live
   entries removed to make room.

2. **Off-by-one at the expiry time.** An entry set at time `t` with `ttl=n` expires at `t + n`,
   and it is expired when `now >= t + n`. Right now `get()` still returns the value at exactly
   `t + n`. The same rule must hold everywhere an entry's liveness matters (`get`, `in`, `keys()`,
   `len()`, `purge_expired()`, and eviction).

3. **`len()` counts expired entries.** `len(cache)` should be the number of live entries, consistent
   with `keys()`.

Everything else should behave as it does today: recency is updated by `set()` and by a successful
`get()` (not by `in` or `keys()`), `keys()` lists live keys from least to most recently used, and
the `hits`/`misses` counters keep their meaning (a `get()` of an expired key is a miss). Please
keep the public API of `TTLCache` unchanged; `ttlcache.memo` and other callers depend on it.
