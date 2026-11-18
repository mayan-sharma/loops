"""Creating, changing and deleting catalogue items."""

from __future__ import annotations

from typing import TYPE_CHECKING

from stockroom.errors import ConflictError, StockError, ValidationError
from stockroom.models import Item
from stockroom.validators import clean_item_changes, clean_new_item, normalize_code

if TYPE_CHECKING:
    from stockroom.context import AppContext


class ItemService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def get(self, sku: str) -> Item:
        return self.ctx.items.require(normalize_code(sku, "SKU"))

    def list(self, category: str | None = None) -> list[Item]:
        items = self.ctx.items.all()
        if category is not None:
            wanted = category.strip().lower()
            items = [i for i in items if i.category == wanted]
        return items

    def create(self, sku: str, name: str, unit_cost, category: str | None = None,
               unit: str | None = None, reorder_level=0) -> Item:
        sku = normalize_code(sku, "SKU")
        fields = clean_new_item(name, unit_cost, category=category, unit=unit,
                                reorder_level=reorder_level)
        if self.ctx.items.exists(sku):
            raise ConflictError(f"item {sku!r} already exists")
        now = self.ctx.timestamp()
        item = Item(sku=sku, **fields, created_at=now, updated_at=now)
        self.ctx.items.add(item)
        self.ctx.record("item.create", "item", item.sku, None, item.to_dict(), now)
        return item

    def update(self, sku: str, **changes) -> tuple[Item, bool]:
        """Apply the given field changes. Returns (item, changed).

        When every given value equals the current one nothing is written and the item
        keeps its ``updated_at``.
        """
        if not any(value is not None for value in changes.values()):
            raise ValidationError("nothing to change (give at least one field)")
        clean = clean_item_changes(changes)
        item = self.get(sku)
        if not item.differs(clean):
            return item, False
        now = self.ctx.timestamp()
        updated = item.with_changes(clean, updated_at=now)
        self.ctx.items.save(updated)
        self.ctx.record("item.update", "item", item.sku, item.to_dict(), updated.to_dict(), now)
        return updated, True

    def delete(self, sku: str) -> Item:
        """Remove an item from the catalogue; it must have no stock and no reservations."""
        item = self.get(sku)
        on_hand = self.ctx.stock.total_for_sku(item.sku)
        if on_hand:
            raise StockError(f"item {item.sku} still has {on_hand} units in stock")
        if self.ctx.reservations.for_sku(item.sku):
            raise StockError(f"item {item.sku} has open reservations")
        self.ctx.items.delete(item.sku)
        self.ctx.record("item.delete", "item", item.sku, item.to_dict(), None)
        return item
