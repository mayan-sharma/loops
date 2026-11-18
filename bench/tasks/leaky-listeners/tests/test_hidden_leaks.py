"""Objects must be freed once nothing outside the bus/cache refers to them."""

import functools
import gc
import weakref

import pytest

from pulse import Dashboard, EventBus, PriceBook


class Loader:
    def __init__(self, prices=None, default=1.0):
        self.prices = dict(prices or {})
        self.default = default
        self.calls = []

    def __call__(self, region, sku):
        self.calls.append((region, sku))
        return self.prices.get(sku, self.default)


class Widget:
    def __init__(self):
        self.seen = []

    def on_event(self, payload):
        self.seen.append(payload)

    def on_other(self, payload):
        self.seen.append(("other", payload))


class Payload:
    def __init__(self, n):
        self.n = n


def collected(ref):
    gc.collect()
    return ref() is None


# --- bound-method subscribers are weak

def test_hidden_subscribed_object_is_freed():
    bus = EventBus()
    widget = Widget()
    bus.subscribe("t", widget.on_event)
    ref = weakref.ref(widget)
    del widget
    assert collected(ref)


def test_hidden_dead_subscription_is_not_called_or_counted():
    bus = EventBus()
    widget = Widget()
    keep = Widget()
    bus.subscribe("t", widget.on_event)
    bus.subscribe("t", keep.on_event)
    bus.subscribe("u", widget.on_other)
    assert bus.listener_count("t") == 2
    ref = weakref.ref(widget)
    del widget
    assert collected(ref)
    assert bus.listener_count("t") == 1
    assert bus.listener_count("u") == 0
    assert bus.publish("t", 7) == 1
    assert bus.publish("u", 8) == 0
    assert keep.seen == [7]


def test_hidden_live_bound_method_still_works_after_gc():
    bus = EventBus()
    widget = Widget()
    bus.subscribe("t", widget.on_event)
    gc.collect()
    assert bus.publish("t", "x") == 1
    assert widget.seen == ["x"]
    assert bus.unsubscribe("t", widget.on_event) is True
    assert bus.publish("t", "y") == 0
    assert widget.seen == ["x"]


def test_hidden_many_subscribers_freed():
    bus = EventBus()
    widgets = [Widget() for _ in range(50)]
    for w in widgets:
        bus.subscribe("t", w.on_event)
        bus.subscribe("u", w.on_other)
    refs = [weakref.ref(w) for w in widgets]
    survivors = widgets[::10]
    del widgets, w
    gc.collect()
    assert sum(r() is not None for r in refs) == len(survivors)
    assert bus.listener_count("t") == len(survivors)
    assert bus.publish("t", 1) == len(survivors)


def test_hidden_dashboard_is_freed_when_dropped():
    bus = EventBus()
    dash = Dashboard(bus, PriceBook("h-eu-1", Loader()), ["A", "B"])
    dash_ref, book_ref = weakref.ref(dash), weakref.ref(dash.book)
    del dash
    assert collected(dash_ref)
    assert collected(book_ref)
    assert bus.listener_count("price.changed") == 0
    assert bus.listener_count("prices.reloaded") == 0


def test_hidden_dropped_dashboard_does_not_react():
    bus = EventBus()
    loader = Loader()
    kept = Dashboard(bus, PriceBook("h-eu-2", loader), ["A"])
    dropped = Dashboard(bus, PriceBook("h-eu-2b", Loader()), ["A"])
    ref = weakref.ref(dropped)
    del dropped
    gc.collect()
    assert ref() is None
    assert bus.publish("price.changed", {"region": "h-eu-2", "sku": "A"}) == 1
    assert kept.updates == 1


# --- strong callables stay

def test_hidden_functions_and_lambdas_are_held_strongly():
    bus = EventBus()
    seen = []

    def handler(payload):
        seen.append(("f", payload))

    bus.subscribe("t", handler)
    bus.subscribe("t", lambda p: seen.append(("lambda", p)))
    bus.subscribe("t", functools.partial(lambda tag, p: seen.append((tag, p)), "partial"))
    del handler
    gc.collect()
    assert bus.listener_count("t") == 3
    assert bus.publish("t", 1) == 3
    assert seen == [("f", 1), ("lambda", 1), ("partial", 1)]


def test_hidden_callable_objects_are_held_strongly():
    class Hook:
        def __init__(self, seen):
            self.seen = seen

        def __call__(self, payload):
            self.seen.append(payload)

    bus = EventBus()
    seen = []
    bus.subscribe("t", Hook(seen))
    gc.collect()
    assert bus.publish("t", "x") == 1
    assert seen == ["x"]


def test_hidden_order_and_dedup_with_mixed_callbacks():
    bus = EventBus()
    seen = []
    widget = Widget()
    first = lambda p: seen.append("first")  # noqa: E731
    bus.subscribe("t", first)
    bus.subscribe("t", widget.on_event)
    bus.subscribe("t", lambda p: seen.append("last"))
    bus.subscribe("t", widget.on_event)
    bus.subscribe("t", first)
    assert bus.listener_count("t") == 3
    bus.publish("t", "w")
    assert seen == ["first", "last"]
    assert widget.seen == ["w"]
    assert bus.unsubscribe("t", first) is True
    assert bus.unsubscribe("t", Widget().on_event) is False
    assert bus.listener_count("t") == 2


# --- history is bounded and per bus

def test_hidden_old_payloads_are_released():
    bus = EventBus(history_size=5)
    first = Payload(0)
    bus.publish("t", first)
    ref = weakref.ref(first)
    del first
    for i in range(1, 5):
        bus.publish("t", Payload(i))
    gc.collect()
    assert ref() is not None  # still one of the last 5
    bus.publish("t", Payload(5))
    assert collected(ref)
    assert [p.n for _, p in bus.history()] == [1, 2, 3, 4, 5]


def test_hidden_history_zero_keeps_nothing():
    bus = EventBus(history_size=0)
    payload = Payload(1)
    bus.publish("t", payload)
    ref = weakref.ref(payload)
    del payload
    assert collected(ref)
    assert bus.history() == []


def test_hidden_history_is_per_bus():
    a, b = EventBus(history_size=3), EventBus(history_size=3)
    a.publish("a", 1)
    b.publish("b", 1)
    a.publish("a", 2)
    b.publish("b", 2)
    assert a.history() == [("a", 1), ("a", 2)]
    assert b.history() == [("b", 1), ("b", 2)]


def test_hidden_bus_is_freed():
    bus = EventBus()
    widget = Widget()
    bus.subscribe("t", widget.on_event)
    for i in range(10):
        bus.publish("t", Payload(i))
    ref = weakref.ref(bus)
    del bus
    assert collected(ref)


def test_hidden_payloads_of_dropped_bus_are_freed():
    bus = EventBus(history_size=100)
    payload = Payload(1)
    bus.publish("t", payload)
    ref = weakref.ref(payload)
    del payload, bus
    assert collected(ref)


def test_hidden_long_run_stays_bounded():
    bus = EventBus(history_size=10)
    refs = []
    for i in range(500):
        p = Payload(i)
        refs.append(weakref.ref(p))
        bus.publish("tick", p)
    del p
    gc.collect()
    assert sum(r() is not None for r in refs) == 10
    assert [p.n for _, p in bus.history()] == list(range(490, 500))


# --- PriceBook cache

def test_hidden_price_book_is_freed():
    book = PriceBook("h-us-1", Loader())
    book.price("A")
    book.price("B")
    ref = weakref.ref(book)
    del book
    assert collected(ref)


def test_hidden_equal_books_do_not_share_prices():
    old = PriceBook("h-us-2", Loader({"A": 1.0}))
    new = PriceBook("h-us-2", Loader({"A": 2.0}))
    assert old == new
    assert old.price("A") == 1.0
    assert new.price("A") == 2.0


def test_hidden_cache_is_per_book():
    first_loader, second_loader = Loader(), Loader()
    first = PriceBook("h-us-3", first_loader)
    second = PriceBook("h-us-3", second_loader)
    first.price("A")
    second.price("A")
    first.price("A")
    second.price("A")
    assert first_loader.calls == [("h-us-3", "A")]
    assert second_loader.calls == [("h-us-3", "A")]


def test_hidden_invalidate_only_clears_own_book():
    a_loader, b_loader = Loader(), Loader()
    a = PriceBook("h-us-4a", a_loader)
    b = PriceBook("h-us-4b", b_loader)
    a.price("A")
    b.price("A")
    a.invalidate()
    a.price("A")
    b.price("A")
    assert len(a_loader.calls) == 2
    assert len(b_loader.calls) == 1


def test_hidden_price_cached_until_invalidated():
    loader = Loader({"A": 1.0, "B": 2.0})
    book = PriceBook("h-us-5", loader)
    assert [book.price(s) for s in "ABAB"] == [1.0, 2.0, 1.0, 2.0]
    loader.prices["A"] = 3.0
    assert book.price("A") == 1.0
    book.invalidate()
    assert book.price("A") == 3.0
    assert loader.calls == [("h-us-5", "A"), ("h-us-5", "B"), ("h-us-5", "A")]


# --- the soak scenario

def test_hidden_server_simulation_leaves_nothing_behind():
    bus = EventBus(history_size=20)
    dash_refs, book_refs, payload_refs = [], [], []
    for i in range(200):
        region = f"h-sim-{i % 3}"
        tab = Dashboard(bus, PriceBook(region, Loader()), [f"SKU-{i % 7}", "SKU-1"])
        dash_refs.append(weakref.ref(tab))
        book_refs.append(weakref.ref(tab.book))
        p = Payload(i)
        payload_refs.append(weakref.ref(p))
        bus.publish("price.changed", {"region": region, "sku": "SKU-1"})
        bus.publish("tick", p)
        del tab, p
    gc.collect()
    assert sum(r() is not None for r in dash_refs) == 0
    assert sum(r() is not None for r in book_refs) == 0
    assert sum(r() is not None for r in payload_refs) == 10
    assert bus.listener_count("price.changed") == 0
    assert len(bus.history()) == 20


def test_hidden_history_size_validation():
    with pytest.raises(ValueError):
        EventBus(history_size=-3)
    assert EventBus().history_size == 100
