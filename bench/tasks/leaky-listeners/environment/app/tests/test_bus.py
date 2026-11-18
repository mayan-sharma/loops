import functools

import pytest

from pulse import EventBus


def test_publish_calls_subscribers_in_order():
    bus = EventBus()
    seen = []
    bus.subscribe("t", lambda p: seen.append(("a", p)))
    bus.subscribe("t", lambda p: seen.append(("b", p)))
    assert bus.publish("t", 1) == 2
    assert seen == [("a", 1), ("b", 1)]


def test_publish_without_subscribers():
    assert EventBus().publish("nobody", {"x": 1}) == 0


def test_topics_are_separate():
    bus = EventBus()
    seen = []
    bus.subscribe("a", seen.append)
    bus.publish("b", 1)
    bus.publish("a", 2)
    assert seen == [2]


def test_subscribing_twice_is_a_no_op():
    bus = EventBus()
    seen = []

    def handler(payload):
        seen.append(payload)

    bus.subscribe("t", handler)
    bus.subscribe("t", handler)
    assert bus.listener_count("t") == 1
    bus.publish("t", "x")
    assert seen == ["x"]


def test_unsubscribe():
    bus = EventBus()
    seen = []
    bus.subscribe("t", seen.append)
    assert bus.unsubscribe("t", seen.append) is True
    assert bus.unsubscribe("t", seen.append) is False
    assert bus.publish("t", 1) == 0
    assert seen == []


def test_bound_method_subscriber():
    class Counter:
        def __init__(self):
            self.n = 0

        def bump(self, payload):
            self.n += payload

    bus = EventBus()
    counter = Counter()
    bus.subscribe("t", counter.bump)
    bus.subscribe("t", counter.bump)
    bus.publish("t", 5)
    assert counter.n == 5
    assert bus.unsubscribe("t", counter.bump) is True
    assert bus.listener_count("t") == 0


def test_partial_subscriber():
    bus = EventBus()
    seen = []
    bus.subscribe("t", functools.partial(lambda tag, p: seen.append((tag, p)), "x"))
    bus.publish("t", 1)
    assert seen == [("x", 1)]


def test_history_keeps_last_events():
    bus = EventBus(history_size=3)
    for i in range(5):
        bus.publish("t", i)
    assert bus.history() == [("t", 2), ("t", 3), ("t", 4)]


def test_history_size_validation():
    with pytest.raises(ValueError):
        EventBus(history_size=-1)
