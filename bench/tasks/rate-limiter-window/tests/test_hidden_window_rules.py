import pytest

from throttle import RateLimited, RateLimiter, SlidingWindow, rate_limited


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def test_hidden_issue_repro_boundary():
    clock = FakeClock()
    limiter = RateLimiter(2, 10, clock=clock)
    assert limiter.allow("k") and limiter.allow("k")
    clock.now = 9.5
    assert not limiter.allow("k")
    clock.now = 10
    assert limiter.allow("k")


def test_hidden_boundary_exact_without_denials():
    clock = FakeClock(100.0)
    limiter = RateLimiter(1, 30, clock=clock)
    assert limiter.allow("k")
    clock.now = 129.999
    assert limiter.remaining("k") == 0
    clock.now = 130.0
    assert limiter.remaining("k") == 1
    assert limiter.retry_after("k") == 0.0
    assert limiter.allow("k")


def test_hidden_sliding_window_boundary():
    w = SlidingWindow(10)
    w.add(0)
    w.add(4)
    assert w.count(9.99) == 2
    assert w.count(10) == 1
    assert w.oldest() == 4
    w.prune(14)
    assert len(w) == 0
    assert w.oldest() is None


def test_hidden_retry_after_points_at_allowed_moment():
    clock = FakeClock()
    limiter = RateLimiter(2, 10, clock=clock)
    limiter.allow("k")
    clock.now = 3
    limiter.allow("k")
    clock.now = 5
    assert not limiter.allow("k")
    assert limiter.retry_after("k") == pytest.approx(5)
    clock.now = 10
    assert limiter.retry_after("k") == 0.0
    assert limiter.allow("k")
    assert limiter.retry_after("k") == pytest.approx(3)
    clock.now = 13
    assert limiter.allow("k")


def test_hidden_denied_requests_do_not_extend_lockout():
    clock = FakeClock()
    limiter = RateLimiter(2, 10, clock=clock)
    assert limiter.allow("k") and limiter.allow("k")
    for t in range(1, 10):
        clock.now = t
        assert not limiter.allow("k")
        assert limiter.remaining("k") == 0
        assert limiter.retry_after("k") == pytest.approx(10 - t)
    clock.now = 10
    assert limiter.allow("k")
    assert limiter.allow("k")
    assert not limiter.allow("k")
    assert limiter.allowed == 4
    assert limiter.denied == 10


def test_hidden_denied_requests_do_not_consume_later_capacity():
    clock = FakeClock()
    limiter = RateLimiter(3, 10, clock=clock)
    for _ in range(3):
        assert limiter.allow("k")
    clock.now = 2
    for _ in range(20):
        assert not limiter.allow("k")
    clock.now = 10
    assert limiter.remaining("k") == 3
    assert [limiter.allow("k") for _ in range(4)] == [True, True, True, False]


def test_hidden_decorator_client_obeys_retry_after():
    clock = FakeClock()
    limiter = RateLimiter(1, 60, clock=clock)
    calls = []

    @rate_limited(limiter, key=lambda token: token)
    def handle(token):
        calls.append(clock.now)
        return "ok"

    assert handle("t1") == "ok"
    clock.now = 20
    with pytest.raises(RateLimited) as first:
        handle("t1")
    assert first.value.retry_after == pytest.approx(40)
    clock.now = 50
    with pytest.raises(RateLimited) as second:
        handle("t1")
    assert second.value.retry_after == pytest.approx(10)
    clock.now += second.value.retry_after
    assert handle("t1") == "ok"
    assert calls == [0, 60]


def test_hidden_queries_do_not_create_state():
    clock = FakeClock()
    limiter = RateLimiter(5, 10, clock=clock)
    assert limiter.remaining("ghost") == 5
    assert limiter.retry_after("ghost") == 0.0
    assert limiter.tracked_keys() == set()
    limiter.allow("real")
    limiter.remaining("other")
    limiter.retry_after("another")
    assert limiter.tracked_keys() == {"real"}


def test_hidden_cleanup_drops_idle_keys():
    clock = FakeClock()
    limiter = RateLimiter(3, 10, clock=clock)
    limiter.allow("a")
    clock.now = 2
    limiter.allow("b")
    limiter.allow("b")
    clock.now = 5
    limiter.allow("c")
    clock.now = 12
    assert limiter.cleanup() == 2
    assert limiter.tracked_keys() == {"c"}
    assert limiter.remaining("c") == 2
    assert limiter.cleanup() == 0
    clock.now = 15
    assert limiter.cleanup() == 1
    assert limiter.tracked_keys() == set()


def test_hidden_cleanup_boundary_and_kept_state_intact():
    clock = FakeClock()
    limiter = RateLimiter(2, 10, clock=clock)
    limiter.allow("a")
    clock.now = 1
    limiter.allow("b")
    limiter.allow("b")
    clock.now = 10
    assert limiter.cleanup() == 1
    assert limiter.tracked_keys() == {"b"}
    assert not limiter.allow("b")
    assert limiter.retry_after("b") == pytest.approx(1)


def test_hidden_cleanup_with_nothing_tracked():
    limiter = RateLimiter(1, 10, clock=FakeClock())
    assert limiter.cleanup() == 0


def test_hidden_automatic_sweep_once_per_window():
    clock = FakeClock()
    limiter = RateLimiter(5, 10, clock=clock)
    clock.now = 3
    limiter.allow("a")
    clock.now = 9
    limiter.allow("b")
    clock.now = 10
    limiter.allow("c")  # 10 - 0 >= 10: sweep; a (t=3) and b still count
    assert limiter.tracked_keys() == {"a", "b", "c"}
    clock.now = 13
    limiter.allow("d")
    clock.now = 20
    limiter.allow("e")  # sweep: a, b, c have aged out; d still counts
    assert limiter.tracked_keys() == {"d", "e"}


def test_hidden_automatic_sweep_uses_construction_time():
    clock = FakeClock(50.0)
    limiter = RateLimiter(1, 10, clock=clock)
    clock.now = 52
    limiter.allow("a")
    clock.now = 60
    limiter.allow("b")  # 60 - 50 >= 10: sweep at 60; a (t=52) still counts
    clock.now = 62
    limiter.allow("c")
    clock.now = 70
    limiter.allow("d")  # 70 - 60 >= 10: sweep; a, b aged out, c (t=62) counts
    assert limiter.tracked_keys() == {"c", "d"}


def test_hidden_explicit_cleanup_resets_sweep_timer():
    clock = FakeClock()
    limiter = RateLimiter(1, 10, clock=clock)
    limiter.allow("a")
    clock.now = 5
    assert limiter.cleanup() == 0
    clock.now = 14
    limiter.allow("b")
    clock.now = 15
    limiter.allow("c")  # 15 - 5 >= 10: sweep; a (t=0) aged out, b counts
    assert limiter.tracked_keys() == {"b", "c"}


def test_hidden_many_idle_keys_are_freed():
    clock = FakeClock()
    limiter = RateLimiter(10, 60, clock=clock)
    for i in range(1000):
        clock.now = i * 0.01
        assert limiter.allow(f"token-{i}")
    assert len(limiter.tracked_keys()) == 1000
    clock.now = 200
    assert limiter.allow("fresh")
    assert limiter.tracked_keys() == {"fresh"}


def test_hidden_reset_and_counters_unchanged():
    clock = FakeClock()
    limiter = RateLimiter(1, 10, clock=clock)
    assert limiter.allow("a")
    assert not limiter.allow("a")
    limiter.reset("a")
    assert limiter.tracked_keys() == set()
    assert limiter.allow("a")
    assert (limiter.allowed, limiter.denied) == (2, 1)
