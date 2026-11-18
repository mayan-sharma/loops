"""Exporting expenses for spreadsheets and other tools."""

from __future__ import annotations

from pathlib import Path

from spendwise.formatters.csv_export import expenses_to_csv, expenses_to_json
from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.services.filters import ExpenseFilter
from spendwise.utils.errors import ValidationError

FORMATS = ("csv", "json")


class ExportService:
    def __init__(self, expenses: ExpenseRepository, categories: CategoryRepository) -> None:
        self.expenses = expenses
        self.categories = categories

    def render(self, flt: ExpenseFilter | None = None, fmt: str = "csv") -> str:
        if fmt not in FORMATS:
            raise ValidationError(f"unknown export format '{fmt}' (use csv or json)")
        items = (flt or ExpenseFilter()).apply(self.expenses.all())
        names = {c.id: c.name for c in self.categories.all()}
        if fmt == "csv":
            return expenses_to_csv(items, names)
        return expenses_to_json(items, names)

    def write(self, path: Path, flt: ExpenseFilter | None = None, fmt: str = "csv") -> int:
        """Write the export to ``path`` and return the number of expenses written."""
        text = self.render(flt, fmt)
        path = Path(path)
        if path.is_dir():
            raise ValidationError(f"{path} is a directory")
        path.write_text(text, encoding="utf-8", newline="")
        return len((flt or ExpenseFilter()).apply(self.expenses.all()))
