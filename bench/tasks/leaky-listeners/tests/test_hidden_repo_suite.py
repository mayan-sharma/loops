"""The repository's own tests (tests/test_bus.py and tests/test_pricing.py), which must keep passing."""

import functools

import pytest

from pulse import Dashboard, EventBus, PriceBook


def test_hidden_publish_calls_subscribers_in_order():
    bus = EventBus()
    seen = []
    bus.subscribe("t", lambda p: seen.append(("a", p)))
    bus.subscribe("t", lambda p: seen.append(("b", p)))
    assert bus.publish("t", 1) == 2
    assert seen == [("a", 1), ("b", 1)]


def test_hidden_publish_without_subscribers():
    assert EventBus().publish("nobody", {"x": 1}) == 0


def test_hidden_topics_are_separate():
    bus = EventBus()
    seen = []
    bus.subscribe("a", seen.append)
    bus.publish("b", 1)
    bus.publish("a", 2)
    assert seen == [2]


def test_hidden_subscribing_twice_is_a_no_op():
    bus = EventBus()
    seen = []

    def handler(payload):
        seen.append(payload)

    bus.subscribe("t", handler)
    bus.subscribe("t", handler)
    assert bus.listener_count("t") == 1
    bus.publish("t", "x")
    assert seen == ["x"]


def test_hidden_unsubscribe():
    bus = EventBus()
    seen = []
    bus.subscribe("t", seen.append)
    assert bus.unsubscribe("t", seen.append) is True
    assert bus.unsubscribe("t", seen.append) is False
    assert bus.publish("t", 1) == 0
    assert seen == []


def test_hidden_bound_method_subscriber():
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


def test_hidden_partial_subscriber():
    bus = EventBus()
    seen = []
    bus.subscribe("t", functools.partial(lambda tag, p: seen.append((tag, p)), "x"))
    bus.publish("t", 1)
    assert seen == [("x", 1)]


def test_hidden_history_keeps_last_events():
    bus = EventBus(history_size=3)
    for i in range(5):
        bus.publish("t", i)
    assert bus.history() == [("t", 2), ("t", 3), ("t", 4)]


def test_hidden_history_size_validation():
    with pytest.raises(ValueError):
        EventBus(history_size=-1)


class Loader:
    def __init__(self, prices):
        self.prices = dict(prices)
        self.calls = []

    def __call__(self, region, sku):
        self.calls.append((region, sku))
        return self.prices[sku]


def test_hidden_price_is_loaded_once_per_sku():
    loader = Loader({"A": 1.5, "B": 2.0})
    book = PriceBook("de", loader)
    assert book.price("A") == 1.5
    assert book.price("A") == 1.5
    assert book.price("B") == 2.0
    assert loader.calls == [("de", "A"), ("de", "B")]


def test_hidden_invalidate_reloads():
    loader = Loader({"A": 1.5})
    book = PriceBook("fr", loader)
    book.price("A")
    loader.prices["A"] = 1.75
    book.invalidate()
    assert book.price("A") == 1.75
    assert len(loader.calls) == 2


def test_hidden_books_for_the_same_region_are_equal():
    assert PriceBook("eu", Loader({})) == PriceBook("eu", Loader({}))
    assert PriceBook("eu", Loader({})) != PriceBook("us", Loader({}))


def test_hidden_dashboard_follows_price_changes():
    loader = Loader({"A": 1.0, "B": 2.0})
    bus = EventBus()
    dash = Dashboard(bus, PriceBook("nl", loader), ["A", "B"])
    assert dash.rows == {"A": 1.0, "B": 2.0}
    loader.prices["A"] = 1.25
    bus.publish("price.changed", {"region": "nl", "sku": "A"})
    assert dash.rows == {"A": 1.25, "B": 2.0}
    bus.publish("price.changed", {"region": "us", "sku": "A"})
    bus.publish("price.changed", {"region": "nl", "sku": "Z"})
    assert dash.updates == 1


def test_hidden_dashboard_reload():
    loader = Loader({"A": 1.0})
    bus = EventBus()
    dash = Dashboard(bus, PriceBook("se", loader), ["A"])
    loader.prices["A"] = 9.0
    bus.publish("prices.reloaded", {"region": "se"})
    assert dash.rows == {"A": 9.0}
    assert dash.updates == 1
