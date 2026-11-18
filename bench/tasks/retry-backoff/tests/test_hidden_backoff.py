import random

import pytest


def retry(**kwargs):
    # Imported per call so the rest of the suite still collects without parcelapi.backoff.
    from parcelapi.backoff import retry as real_retry

    return real_retry(**kwargs)


class Flaky:
    """Raises the queued exceptions in order, then returns 'done'."""

    def __init__(self, *errors):
        self.errors = list(errors)
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.errors:
            raise self.errors.pop(0)
        return "done"


def test_hidden_success_first_try_no_sleep():
    sleeps = []
    fn = retry(sleep=sleeps.append)(Flaky())
    assert fn() == "done"
    assert sleeps == []


def test_hidden_default_delays():
    sleeps = []
    flaky = Flaky(ValueError("a"), ValueError("b"))
    fn = retry(sleep=sleeps.append)(flaky)
    assert fn() == "done"
    assert sleeps == [0.5, 1.0]
    assert len(flaky.calls) == 3


def test_hidden_exponential_with_cap():
    sleeps = []
    flaky = Flaky(*[OSError(i) for i in range(6)])
    fn = retry(attempts=7, base_delay=1, factor=3, max_delay=20, sleep=sleeps.append)(flaky)
    assert fn() == "done"
    assert sleeps == [1, 3, 9, 20, 20, 20]


def test_hidden_gives_up_and_raises_last_exception():
    sleeps = []
    errors = [KeyError("first"), KeyError("second"), KeyError("third"), KeyError("fourth")]
    flaky = Flaky(*errors)
    fn = retry(attempts=4, base_delay=0.25, sleep=sleeps.append)(flaky)
    with pytest.raises(KeyError) as info:
        fn()
    assert info.value is errors[3]
    assert sleeps == [0.25, 0.5, 1.0]
    assert len(flaky.calls) == 4


def test_hidden_single_attempt_never_sleeps():
    sleeps = []
    err = RuntimeError("x")
    fn = retry(attempts=1, sleep=sleeps.append)(Flaky(err))
    with pytest.raises(RuntimeError) as info:
        fn()
    assert info.value is err
    assert sleeps == []


def test_hidden_non_retryable_propagates_immediately():
    sleeps = []
    flaky = Flaky(TimeoutError("t"), ValueError("bad input"), TimeoutError("t2"))
    fn = retry(attempts=5, retry_on=(TimeoutError,), sleep=sleeps.append)(flaky)
    with pytest.raises(ValueError, match="bad input"):
        fn()
    assert sleeps == [0.5]
    assert len(flaky.calls) == 2


def test_hidden_retry_on_includes_subclasses_and_multiple_types():
    class Base(Exception):
        pass

    class Child(Base):
        pass

    sleeps = []
    flaky = Flaky(Child(), KeyError("k"), Base())
    fn = retry(attempts=4, retry_on=(Base, LookupError), sleep=sleeps.append)(flaky)
    assert fn() == "done"
    assert len(sleeps) == 3


def test_hidden_arguments_passed_on_every_attempt():
    flaky = Flaky(ConnectionError(), ConnectionError())
    fn = retry(sleep=lambda d: None)(flaky)
    assert fn(1, 2, key="v") == "done"
    assert flaky.calls == [((1, 2), {"key": "v"})] * 3


def test_hidden_return_value_passed_through():
    @retry(sleep=lambda d: None)
    def compute(x, y=10):
        return {"sum": x + y}

    assert compute(1) == {"sum": 11}
    assert compute(1, y=2) == {"sum": 3}


def test_hidden_wraps_metadata():
    @retry(attempts=2, sleep=lambda d: None)
    def fetch_rates(currency):
        """Fetch exchange rates."""
        return currency

    assert fetch_rates.__name__ == "fetch_rates"
    assert fetch_rates.__doc__ == "Fetch exchange rates."


def test_hidden_zero_delay_still_sleeps():
    sleeps = []
    fn = retry(attempts=3, base_delay=0, sleep=sleeps.append)(Flaky(OSError(), OSError()))
    assert fn() == "done"
    assert sleeps == [0, 0]


def test_hidden_full_jitter_uses_rng_in_order():
    sleeps = []
    flaky = Flaky(*[OSError() for _ in range(5)])
    fn = retry(
        attempts=6, base_delay=1.0, factor=2.0, max_delay=5.0, jitter=True,
        sleep=sleeps.append, rng=random.Random(1234),
    )(flaky)
    assert fn() == "done"
    expected_rng = random.Random(1234)
    expected = [expected_rng.uniform(0, d) for d in (1.0, 2.0, 4.0, 5.0, 5.0)]
    assert sleeps == expected
    assert all(0 <= s <= cap for s, cap in zip(sleeps, (1.0, 2.0, 4.0, 5.0, 5.0)))


def test_hidden_jitter_rng_shared_across_calls():
    sleeps = []
    rng = random.Random(99)

    errors = [OSError() for _ in range(3)]
    state = {"n": 0}

    @retry(attempts=2, base_delay=2.0, jitter=True, sleep=sleeps.append, rng=rng)
    def op():
        state["n"] += 1
        if state["n"] in (1, 3, 5):
            raise errors.pop(0)
        return state["n"]

    assert op() == 2
    assert op() == 4
    expected_rng = random.Random(99)
    assert sleeps == [expected_rng.uniform(0, 2.0), expected_rng.uniform(0, 2.0)]


def test_hidden_jitter_default_rng_within_bounds():
    sleeps = []
    fn = retry(attempts=4, base_delay=1.0, jitter=True, sleep=sleeps.append)(
        Flaky(OSError(), OSError(), OSError())
    )
    assert fn() == "done"
    assert len(sleeps) == 3
    assert all(0 <= s <= cap for s, cap in zip(sleeps, (1.0, 2.0, 4.0)))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"attempts": 0},
        {"attempts": -1},
        {"base_delay": -0.1},
        {"max_delay": -1},
        {"factor": 0.5},
    ],
)
def test_hidden_invalid_arguments(kwargs):
    with pytest.raises(ValueError):
        retry(**kwargs)
