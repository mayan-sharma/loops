"""Persistence for expenses (``expenses.json`` in the data directory).

File layout::

    {"version": 1, "expenses": [{"id": 1, "date": "2024-03-02", "amount_cents": 5420,
                                 "category": "groceries", "merchant": "Whole Foods"}]}
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

from spendwise.models.expense import Expense
from spendwise.repositories.json_store import JsonStore
from spendwise.utils.config import EXPENSES_FILE
from spendwise.utils.errors import NotFoundError, StorageError

FILE_VERSION = 1


class ExpenseRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / EXPENSES_FILE, {"version": FILE_VERSION, "expenses": []})
        self._cache: list[Expense] | None = None

    # -- reading ---------------------------------------------------------------

    def _load(self) -> list[Expense]:
        if self._cache is None:
            raw = self.store.load()
            if not isinstance(raw, dict) or not isinstance(raw.get("expenses"), list):
                raise StorageError(self.store.path, "expected an object with an 'expenses' list")
            if raw.get("version", FILE_VERSION) != FILE_VERSION:
                raise StorageError(self.store.path, f"unsupported file version {raw.get('version')}")
            self._cache = [Expense.from_dict(item) for item in raw["expenses"]]
        return self._cache

    def all(self) -> list[Expense]:
        """Every expense, ordered by date and then id."""
        return sorted(self._load(), key=lambda e: (e.date, e.id))

    def find(self, predicate: Callable[[Expense], bool]) -> list[Expense]:
        return [e for e in self.all() if predicate(e)]

    def get(self, expense_id: int) -> Expense:
        for expense in self._load():
            if expense.id == expense_id:
                return expense
        raise NotFoundError(f"no expense with id {expense_id}")

    def count(self) -> int:
        return len(self._load())

    def merchants(self) -> list[str]:
        return sorted({e.merchant for e in self._load()}, key=str.lower)

    # -- writing ---------------------------------------------------------------

    def next_id(self) -> int:
        return max((e.id for e in self._load()), default=0) + 1

    def add(self, expense: Expense) -> Expense:
        """Store ``expense`` under a fresh id and return the stored record."""
        stored = expense.with_id(self.next_id())
        self._load().append(stored)
        self._flush()
        return stored

    def add_many(self, expenses: Iterable[Expense]) -> list[Expense]:
        stored = []
        for expense in expenses:
            record = expense.with_id(self.next_id())
            self._load().append(record)
            stored.append(record)
        self._flush()
        return stored

    def replace(self, expense: Expense) -> None:
        """Overwrite the stored expense that has the same id."""
        items = self._load()
        for index, current in enumerate(items):
            if current.id == expense.id:
                items[index] = expense
                self._flush()
                return
        raise NotFoundError(f"no expense with id {expense.id}")

    def delete(self, expense_id: int) -> None:
        items = self._load()
        for index, expense in enumerate(items):
            if expense.id == expense_id:
                del items[index]
                self._flush()
                return
        raise NotFoundError(f"no expense with id {expense_id}")

    def _flush(self) -> None:
        records = [e.to_dict() for e in sorted(self._load(), key=lambda e: e.id)]
        self.store.save({"version": FILE_VERSION, "expenses": records})
