import pytest

from ttlcache import TTLCache


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def test_hidden_set_get():
    cache = TTLCache(3, clock=FakeClock())
    cache.set("a", 1)
    assert cache.get("a") == 1
    assert cache.get("b") is None
    assert cache.get("b", "dflt") == "dflt"
    assert cache.hits == 1 and cache.misses == 2


def test_hidden_overwrite_keeps_size():
    cache = TTLCache(2, clock=FakeClock())
    cache.set("a", 1)
    cache.set("a", 2)
    assert cache.get("a") == 2
    assert len(cache) == 1


def test_hidden_lru_eviction():
    cache = TTLCache(2, clock=FakeClock())
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")
    cache.set("c", 3)
    assert "b" not in cache
    assert cache.keys() == ["a", "c"]
    assert cache.evictions == 1


def test_hidden_entry_expires():
    clock = FakeClock()
    cache = TTLCache(3, default_ttl=10, clock=clock)
    cache.set("a", 1)
    cache.set("b", 2, ttl=100)
    clock.advance(50)
    assert cache.get("a") is None
    assert cache.get("b") == 2


def test_hidden_no_ttl_never_expires():
    clock = FakeClock()
    cache = TTLCache(3, clock=clock)
    cache.set("a", 1)
    clock.advance(1e9)
    assert cache.get("a") == 1


def test_hidden_delete_and_clear():
    cache = TTLCache(3, clock=FakeClock())
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.delete("a") is True
    assert cache.delete("a") is False
    cache.clear()
    assert len(cache) == 0


def test_hidden_purge_expired():
    clock = FakeClock()
    cache = TTLCache(5, clock=clock)
    cache.set("a", 1, ttl=1)
    cache.set("b", 2, ttl=10)
    clock.advance(5)
    assert cache.purge_expired() == 1
    assert cache.keys() == ["b"]


def test_hidden_validation():
    with pytest.raises(ValueError):
        TTLCache(0)
    with pytest.raises(ValueError):
        TTLCache(1, default_ttl=0)
    cache = TTLCache(1, clock=FakeClock())
    with pytest.raises(ValueError):
        cache.set("a", 1, ttl=-1)
