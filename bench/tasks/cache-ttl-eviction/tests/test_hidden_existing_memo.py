from ttlcache import TTLCache, memoize


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_hidden_memoize_caches_results():
    calls = []
    cache = TTLCache(10, clock=FakeClock())

    @memoize(cache)
    def square(x):
        calls.append(x)
        return x * x

    assert square(3) == 9
    assert square(3) == 9
    assert square(4) == 16
    assert calls == [3, 4]


def test_hidden_memoize_ttl():
    clock = FakeClock()
    cache = TTLCache(10, clock=clock)
    calls = []

    @memoize(cache, ttl=5)
    def fetch(name):
        calls.append(name)
        return name.upper()

    fetch("a")
    clock.now = 3
    fetch("a")
    clock.now = 100
    fetch("a")
    assert calls == ["a", "a"]


def test_hidden_memoize_none_result_is_cached():
    cache = TTLCache(10, clock=FakeClock())
    calls = []

    @memoize(cache)
    def nothing():
        calls.append(1)
        return None

    nothing()
    nothing()
    assert calls == [1]


def test_hidden_invalidate_and_custom_key():
    cache = TTLCache(10, clock=FakeClock())
    calls = []

    @memoize(cache, key=lambda user_id, **_: f"user:{user_id}")
    def load(user_id, verbose=False):
        calls.append(user_id)
        return {"id": user_id}

    load(1)
    load(1, verbose=True)
    assert calls == [1]
    assert "user:1" in cache
    assert load.invalidate(1) is True
    load(1)
    assert calls == [1, 1]
