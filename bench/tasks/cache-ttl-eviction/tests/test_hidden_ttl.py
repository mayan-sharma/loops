from ttlcache import TTLCache, memoize


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def test_hidden_issue_repro():
    clock = FakeClock()
    cache = TTLCache(2, clock=clock)
    cache.set("user:1", "ada")
    cache.set("token", "abc", ttl=5)
    clock.now = 6
    cache.set("user:2", "bob")
    assert cache.get("user:1") == "ada"
    assert cache.get("user:2") == "bob"
    assert cache.get("token") is None
    assert cache.evictions == 0


def test_hidden_get_at_expiry_boundary():
    clock = FakeClock(100.0)
    cache = TTLCache(4, clock=clock)
    cache.set("a", 1, ttl=10)
    clock.now = 109.999
    assert cache.get("a") == 1
    clock.now = 110.0
    assert cache.get("a") is None
    assert cache.get("a", "gone") == "gone"


def test_hidden_default_ttl_boundary():
    clock = FakeClock()
    cache = TTLCache(4, default_ttl=3, clock=clock)
    cache.set("a", 1)
    clock.now = 3
    assert cache.get("a") is None
    assert cache.misses == 1 and cache.hits == 0


def test_hidden_contains_keys_len_at_boundary():
    clock = FakeClock()
    cache = TTLCache(4, clock=clock)
    cache.set("a", 1, ttl=5)
    cache.set("b", 2, ttl=8)
    clock.now = 5
    assert "a" not in cache
    assert "b" in cache
    assert cache.keys() == ["b"]
    assert len(cache) == 1
    clock.now = 8
    assert "b" not in cache
    assert cache.keys() == []
    assert len(cache) == 0


def test_hidden_purge_at_boundary():
    clock = FakeClock()
    cache = TTLCache(4, clock=clock)
    cache.set("a", 1, ttl=5)
    cache.set("b", 2, ttl=6)
    clock.now = 5
    assert cache.purge_expired() == 1
    assert cache.keys() == ["b"]


def test_hidden_len_counts_only_live():
    clock = FakeClock()
    cache = TTLCache(10, clock=clock)
    for i in range(5):
        cache.set(f"short{i}", i, ttl=1)
    for i in range(3):
        cache.set(f"long{i}", i, ttl=100)
    cache.set("forever", 0)
    assert len(cache) == 9
    clock.now = 2
    assert len(cache) == 4
    assert len(cache) == len(cache.keys())
    clock.now = 1000
    assert len(cache) == 1


def test_hidden_expired_not_lru_does_not_cost_live_entry():
    clock = FakeClock()
    cache = TTLCache(2, clock=clock)
    cache.set("a", 1, ttl=100)
    cache.set("b", 2, ttl=5)
    clock.now = 10
    cache.set("c", 3)
    assert cache.keys() == ["a", "c"]
    assert cache.evictions == 0


def test_hidden_expiry_boundary_frees_capacity():
    clock = FakeClock()
    cache = TTLCache(2, clock=clock)
    cache.set("a", 1, ttl=100)
    cache.set("b", 2, ttl=5)
    clock.now = 5
    cache.set("c", 3)
    assert cache.get("a") == 1
    assert cache.get("c") == 3
    assert cache.evictions == 0


def test_hidden_all_expired_full_cache():
    clock = FakeClock()
    cache = TTLCache(3, clock=clock)
    for key in "xyz":
        cache.set(key, key, ttl=1)
    clock.now = 1
    for key in "abc":
        cache.set(key, key.upper())
    assert cache.keys() == ["a", "b", "c"]
    assert len(cache) == 3
    assert cache.evictions == 0
    assert [cache.get(k) for k in "abc"] == ["A", "B", "C"]


def test_hidden_lru_among_live_after_purge():
    clock = FakeClock()
    cache = TTLCache(3, clock=clock)
    cache.set("a", 1, ttl=100)
    cache.set("b", 2, ttl=5)
    cache.set("c", 3, ttl=100)
    assert cache.get("a") == 1  # order now b, c, a
    clock.now = 5
    cache.set("d", 4)  # b expired: dropped, nothing evicted
    assert cache.evictions == 0
    assert cache.keys() == ["c", "a", "d"]
    cache.set("e", 5)  # full of live entries: evict LRU live entry, c
    assert cache.evictions == 1
    assert cache.keys() == ["a", "d", "e"]
    assert "c" not in cache


def test_hidden_contains_and_keys_do_not_touch_recency():
    clock = FakeClock()
    cache = TTLCache(2, clock=clock)
    cache.set("a", 1)
    cache.set("b", 2)
    assert "a" in cache
    cache.keys()
    cache.set("c", 3)
    assert cache.keys() == ["b", "c"]


def test_hidden_failed_get_on_expired_is_miss_and_no_recency():
    clock = FakeClock()
    cache = TTLCache(3, clock=clock)
    cache.set("a", 1, ttl=2)
    cache.set("b", 2)
    clock.now = 2
    assert cache.get("a") is None
    assert cache.misses == 1
    assert cache.keys() == ["b"]
    assert len(cache) == 1


def test_hidden_overwrite_refreshes_ttl_and_recency():
    clock = FakeClock()
    cache = TTLCache(2, clock=clock)
    cache.set("a", 1, ttl=5)
    cache.set("b", 2)
    clock.now = 4
    cache.set("a", 10, ttl=5)  # now expires at 9 and is most recent
    clock.now = 8
    assert cache.get("a") == 10
    cache.set("c", 3)  # evicts b (LRU live)
    assert cache.keys() == ["a", "c"]
    clock.now = 9
    assert "a" not in cache
    assert len(cache) == 1


def test_hidden_mixed_workload_eviction_count():
    clock = FakeClock()
    cache = TTLCache(3, clock=clock)
    cache.set("u1", "a")
    cache.set("t1", "x", ttl=1)
    cache.set("t2", "y", ttl=1)
    clock.now = 1
    cache.set("u2", "b")
    cache.set("u3", "c")
    assert cache.evictions == 0
    assert cache.keys() == ["u1", "u2", "u3"]
    cache.set("u4", "d")
    assert cache.evictions == 1
    assert cache.keys() == ["u2", "u3", "u4"]


def test_hidden_memoize_recomputes_at_boundary():
    clock = FakeClock()
    cache = TTLCache(10, clock=clock)
    calls = []

    @memoize(cache, ttl=5)
    def fetch(name):
        calls.append(name)
        return name.upper()

    assert fetch("a") == "A"
    clock.now = 4.5
    fetch("a")
    clock.now = 5
    fetch("a")
    assert calls == ["a", "a"]


def test_hidden_memoize_keeps_long_lived_results():
    clock = FakeClock()
    cache = TTLCache(2, clock=clock)
    calls = []

    @memoize(cache)
    def user(uid):
        calls.append(("user", uid))
        return {"id": uid}

    @memoize(cache, ttl=1)
    def token(uid):
        calls.append(("token", uid))
        return f"tok{uid}"

    user(1)
    token(1)
    clock.now = 1
    user(2)  # token(1) is expired; user(1) must survive
    user(1)
    assert calls == [("user", 1), ("token", 1), ("user", 2)]
