"""Per-region price lookups with a cache.

PriceBook(region, loader)
    Prices for one region. `loader(region, sku)` fetches a price (it is slow: it talks
    to the pricing service).

book.price(sku)
    The price of `sku`. Cached per book: for each SKU the book calls its loader at most
    once until `invalidate()` is called.

book.invalidate()
    Forget the prices cached by this book (other books keep theirs).

Two price books are equal when they cover the same region. A book that is no longer
referenced anywhere must be freed together with its cached prices.
"""

class PriceBook:
    def __init__(self, region, loader):
        self.region = region
        self._loader = loader
        self._cache = {}

    def __repr__(self):
        return f"PriceBook({self.region!r})"

    def __eq__(self, other):
        if not isinstance(other, PriceBook):
            return NotImplemented
        return self.region == other.region

    def __hash__(self):
        return hash(self.region)

    def price(self, sku):
        if sku not in self._cache:
            self._cache[sku] = self._loader(self.region, sku)
        return self._cache[sku]

    def invalidate(self):
        self._cache.clear()
