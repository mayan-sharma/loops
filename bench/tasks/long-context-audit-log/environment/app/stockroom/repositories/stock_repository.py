"""Stock levels in ``stock.json``: one row per (sku, location) with a positive quantity."""

from __future__ import annotations

from stockroom.errors import StorageError
from stockroom.models import StockLevel
from stockroom.repositories.json_store import JsonStore


class StockRepository:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def levels(self, sku: str | None = None, location: str | None = None) -> list[StockLevel]:
        rows = [StockLevel.from_dict(r) for r in self.store.load()]
        for row in rows:
            if row.quantity < 0:
                raise StorageError(f"negative stock for {row.key} in {self.store.path}")
        if sku is not None:
            rows = [r for r in rows if r.sku == sku]
        if location is not None:
            rows = [r for r in rows if r.location == location]
        return sorted(rows, key=lambda r: (r.sku, r.location))

    def quantity(self, sku: str, location: str) -> int:
        for row in self.levels(sku=sku, location=location):
            return row.quantity
        return 0

    def level(self, sku: str, location: str) -> StockLevel:
        """The stock level, with quantity 0 when there is no row."""
        return StockLevel(sku, location, self.quantity(sku, location))

    def total_for_sku(self, sku: str) -> int:
        return sum(r.quantity for r in self.levels(sku=sku))

    def total_at_location(self, location: str) -> int:
        return sum(r.quantity for r in self.levels(location=location))

    def set_quantity(self, sku: str, location: str, quantity: int) -> StockLevel:
        return self.set_many([(sku, location, quantity)])[0]

    def set_many(self, changes: list[tuple[str, str, int]]) -> list[StockLevel]:
        """Set several quantities with a single write; 0 removes the row."""
        rows = {(r.sku, r.location): r for r in self.levels()}
        result = []
        for sku, location, quantity in changes:
            if quantity < 0:
                raise ValueError(f"negative quantity for {sku}@{location}")
            level = StockLevel(sku, location, quantity)
            if quantity == 0:
                rows.pop((sku, location), None)
            else:
                rows[(sku, location)] = level
            result.append(level)
        ordered = sorted(rows.values(), key=lambda r: (r.sku, r.location))
        self.store.save([r.to_dict() for r in ordered])
        return result
