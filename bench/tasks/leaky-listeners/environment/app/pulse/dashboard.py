"""A live pricing view, one per open browser tab."""


class Dashboard:
    """Shows the prices of `skus` from `book` and follows price events on `bus`.

    Topics:
      "price.changed"    payload {"region": str, "sku": str}: refresh that row if it is ours
      "prices.reloaded"  payload {"region": str}: drop cached prices and refresh every row

    A dashboard has no close(): when the tab goes away the server just drops its
    reference, and the dashboard must be freed.
    """

    def __init__(self, bus, book, skus):
        self.book = book
        self.skus = list(skus)
        self.rows = {}
        self.updates = 0
        bus.subscribe("price.changed", self.on_price_changed)
        bus.subscribe("prices.reloaded", self.on_prices_reloaded)
        self.refresh()

    def refresh(self):
        self.rows = {sku: self.book.price(sku) for sku in self.skus}

    def on_price_changed(self, payload):
        if payload["region"] == self.book.region and payload["sku"] in self.skus:
            self.book.invalidate()
            self.rows[payload["sku"]] = self.book.price(payload["sku"])
            self.updates += 1

    def on_prices_reloaded(self, payload):
        if payload["region"] == self.book.region:
            self.book.invalidate()
            self.refresh()
            self.updates += 1
