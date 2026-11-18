"""Items in ``items.json``, kept sorted by SKU."""

from __future__ import annotations

from stockroom.errors import ConflictError, NotFoundError
from stockroom.models import Item
from stockroom.repositories.json_store import JsonStore


class ItemRepository:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def all(self) -> list[Item]:
        return sorted((Item.from_dict(r) for r in self.store.load()), key=lambda i: i.sku)

    def get(self, sku: str) -> Item | None:
        for item in self.all():
            if item.sku == sku:
                return item
        return None

    def require(self, sku: str) -> Item:
        item = self.get(sku)
        if item is None:
            raise NotFoundError(f"no item {sku!r}")
        return item

    def exists(self, sku: str) -> bool:
        return self.get(sku) is not None

    def add(self, item: Item) -> None:
        items = self.all()
        if any(existing.sku == item.sku for existing in items):
            raise ConflictError(f"item {item.sku!r} already exists")
        self._write([*items, item])

    def save(self, item: Item) -> None:
        """Replace the stored item with the same SKU."""
        items = [i for i in self.all() if i.sku != item.sku]
        self._write([*items, item])

    def save_many(self, items: list[Item]) -> None:
        """Add or replace several items with a single write (imports)."""
        by_sku = {i.sku: i for i in self.all()}
        for item in items:
            by_sku[item.sku] = item
        self._write(list(by_sku.values()))

    def delete(self, sku: str) -> None:
        items = self.all()
        remaining = [i for i in items if i.sku != sku]
        if len(remaining) == len(items):
            raise NotFoundError(f"no item {sku!r}")
        self._write(remaining)

    def _write(self, items: list[Item]) -> None:
        self.store.save([i.to_dict() for i in sorted(items, key=lambda i: i.sku)])
