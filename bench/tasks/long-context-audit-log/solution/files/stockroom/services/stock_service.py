"""Stock at one location: receiving goods, issuing them, and cycle counts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from stockroom.errors import StockError
from stockroom.models import Item, Location, StockLevel
from stockroom.validators import normalize_code, parse_count, parse_quantity

if TYPE_CHECKING:
    from stockroom.context import AppContext


class StockService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def levels(self, sku: str | None = None, location: str | None = None) -> list[StockLevel]:
        if sku is not None:
            sku = normalize_code(sku, "SKU")
        if location is not None:
            location = normalize_code(location, "location code")
        return self.ctx.stock.levels(sku=sku, location=location)

    def receive(self, sku: str, location: str, quantity) -> StockLevel:
        """Goods arriving: add ``quantity`` units of ``sku`` at ``location``."""
        item, place = self._resolve(sku, location)
        quantity = parse_quantity(quantity)
        self._check_room(place, quantity)
        before = self.ctx.stock.level(item.sku, place.code)
        after = self.ctx.stock.set_quantity(item.sku, place.code, before.quantity + quantity)
        self._record("stock.receive", before, after)
        return after

    def issue(self, sku: str, location: str, quantity) -> StockLevel:
        """Goods leaving (picked for an order, scrapped, ...)."""
        item, place = self._resolve(sku, location)
        quantity = parse_quantity(quantity)
        on_hand = self.ctx.stock.quantity(item.sku, place.code)
        if quantity > on_hand:
            raise StockError(
                f"insufficient stock of {item.sku} at {place.code}: "
                f"{on_hand} on hand, {quantity} requested"
            )
        after = self.ctx.stock.set_quantity(item.sku, place.code, on_hand - quantity)
        self._record("stock.issue", StockLevel(item.sku, place.code, on_hand), after)
        return after

    def count(self, sku: str, location: str, counted) -> tuple[StockLevel, StockLevel]:
        """A cycle count: set the quantity to what was counted. Returns (before, after).

        When the count matches the books nothing is written.
        """
        item, place = self._resolve(sku, location)
        counted = parse_count(counted, "counted quantity")
        before = self.ctx.stock.level(item.sku, place.code)
        if counted == before.quantity:
            return before, before
        if counted > before.quantity:
            self._check_room(place, counted - before.quantity)
        after = self.ctx.stock.set_quantity(item.sku, place.code, counted)
        self._record("stock.count", before, after)
        return before, after

    def _record(self, action: str, before: StockLevel, after: StockLevel) -> None:
        self.ctx.record(action, "stock", after.key, before.to_dict(), after.to_dict())

    def _resolve(self, sku: str, location: str) -> tuple[Item, Location]:
        item = self.ctx.items.require(normalize_code(sku, "SKU"))
        place = self.ctx.locations.require(normalize_code(location, "location code"))
        return item, place

    def _check_room(self, place: Location, extra_units: int) -> None:
        room = place.room_for(self.ctx.stock.total_at_location(place.code))
        if room is not None and extra_units > room:
            raise StockError(f"location {place.code} has room for {room} more units")
