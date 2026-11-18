import pytest

from throttle import RateLimited, RateLimiter, SlidingWindow, rate_limited


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def test_hidden_allows_up_to_limit():
    limiter = RateLimiter(3, 10, clock=FakeClock())
    assert [limiter.allow("a") for _ in range(4)] == [True, True, True, False]
    assert limiter.allowed == 3
    assert limiter.denied == 1


def test_hidden_keys_are_independent():
    limiter = RateLimiter(1, 10, clock=FakeClock())
    assert limiter.allow("a")
    assert limiter.allow("b")
    assert not limiter.allow("a")


def test_hidden_window_slides():
    clock = FakeClock()
    limiter = RateLimiter(2, 10, clock=clock)
    assert limiter.allow("a")
    clock.now = 4
    assert limiter.allow("a")
    clock.now = 11
    assert limiter.allow("a")


def test_hidden_remaining():
    limiter = RateLimiter(3, 10, clock=FakeClock())
    limiter.allow("a")
    assert limiter.remaining("a") == 2


def test_hidden_reset():
    limiter = RateLimiter(1, 10, clock=FakeClock())
    limiter.allow("a")
    limiter.reset("a")
    assert limiter.allow("a")


def test_hidden_validation():
    with pytest.raises(ValueError):
        RateLimiter(0, 10)
    with pytest.raises(ValueError):
        RateLimiter(1, 0)


def test_hidden_decorator():
    clock = FakeClock()
    limiter = RateLimiter(1, 10, clock=clock)

    @rate_limited(limiter, key=lambda user: user)
    def fetch(user):
        return f"data for {user}"

    assert fetch("ada") == "data for ada"
    clock.now = 4
    with pytest.raises(RateLimited) as info:
        fetch("ada")
    assert info.value.key == "ada"
    assert info.value.retry_after == pytest.approx(6)
    assert fetch("bob") == "data for bob"


def test_hidden_sliding_window_counts_recent():
    w = SlidingWindow(10)
    w.add(0)
    w.add(5)
    assert w.count(3) == 2
    assert w.count(12) == 1
    assert w.oldest() == 5
