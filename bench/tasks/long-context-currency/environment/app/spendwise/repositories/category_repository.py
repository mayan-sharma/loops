"""Persistence for categories (``categories.json`` in the data directory).

File layout: a JSON list of ``{"id", "name", "monthly_budget_cents"?}`` objects.
"""

from __future__ import annotations

from pathlib import Path

from spendwise.models.category import UNCATEGORIZED, Category
from spendwise.repositories.json_store import JsonStore
from spendwise.utils.config import CATEGORIES_FILE
from spendwise.utils.errors import NotFoundError, StorageError, ValidationError


class CategoryRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / CATEGORIES_FILE, [])
        self._cache: dict[str, Category] | None = None

    def _load(self) -> dict[str, Category]:
        if self._cache is None:
            raw = self.store.load()
            if not isinstance(raw, list):
                raise StorageError(self.store.path, "expected a list of categories")
            categories = {}
            for item in raw:
                category = Category.from_dict(item)
                if category.id in categories:
                    raise StorageError(self.store.path, f"duplicate category '{category.id}'")
                categories[category.id] = category
            categories.setdefault(UNCATEGORIZED.id, UNCATEGORIZED)
            self._cache = categories
        return self._cache

    def all(self) -> list[Category]:
        """Every category ordered by display name."""
        return sorted(self._load().values(), key=lambda c: c.name.lower())

    def ids(self) -> list[str]:
        return sorted(self._load())

    def exists(self, category_id: str) -> bool:
        return category_id in self._load()

    def get(self, category_id: str) -> Category:
        try:
            return self._load()[category_id]
        except KeyError:
            raise NotFoundError(f"unknown category '{category_id}'") from None

    def name_for(self, category_id: str) -> str:
        """Display name, falling back to the id for categories that were deleted."""
        category = self._load().get(category_id)
        return category.name if category else category_id

    def budgeted(self) -> list[Category]:
        return [c for c in self.all() if c.has_budget]

    def add(self, category: Category) -> Category:
        if category.id in self._load():
            raise ValidationError(f"category '{category.id}' already exists")
        self._load()[category.id] = category
        self._flush()
        return category

    def _flush(self) -> None:
        records = [c.to_dict() for c in self.all() if c.id != UNCATEGORIZED.id]
        self.store.save(records)
