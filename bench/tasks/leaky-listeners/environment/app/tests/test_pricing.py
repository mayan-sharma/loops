from pulse import Dashboard, EventBus, PriceBook


class Loader:
    def __init__(self, prices):
        self.prices = dict(prices)
        self.calls = []

    def __call__(self, region, sku):
        self.calls.append((region, sku))
        return self.prices[sku]


def test_price_is_loaded_once_per_sku():
    loader = Loader({"A": 1.5, "B": 2.0})
    book = PriceBook("de", loader)
    assert book.price("A") == 1.5
    assert book.price("A") == 1.5
    assert book.price("B") == 2.0
    assert loader.calls == [("de", "A"), ("de", "B")]


def test_invalidate_reloads():
    loader = Loader({"A": 1.5})
    book = PriceBook("fr", loader)
    book.price("A")
    loader.prices["A"] = 1.75
    book.invalidate()
    assert book.price("A") == 1.75
    assert len(loader.calls) == 2


def test_books_for_the_same_region_are_equal():
    assert PriceBook("eu", Loader({})) == PriceBook("eu", Loader({}))
    assert PriceBook("eu", Loader({})) != PriceBook("us", Loader({}))


def test_dashboard_follows_price_changes():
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


def test_dashboard_reload():
    loader = Loader({"A": 1.0})
    bus = EventBus()
    dash = Dashboard(bus, PriceBook("se", loader), ["A"])
    loader.prices["A"] = 9.0
    bus.publish("prices.reloaded", {"region": "se"})
    assert dash.rows == {"A": 9.0}
    assert dash.updates == 1
