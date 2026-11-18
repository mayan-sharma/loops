"""Importing expenses from a bank's CSV export.

Expected columns (header row, any order): ``date``, ``amount``, ``merchant`` and
optionally ``category`` and ``note``. Bank exports list spending as negative
numbers, so amounts are negated on import unless ``spending_is_positive`` is set.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from spendwise.models.expense import Expense
from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.utils.amounts import parse_amount
from spendwise.utils.dates import parse_date
from spendwise.utils.errors import SpendwiseError, ValidationError

REQUIRED_COLUMNS = {"date", "amount", "merchant"}


@dataclass
class ImportReport:
    imported: list[Expense] = field(default_factory=list)
    rejected: list[tuple[int, str]] = field(default_factory=list)  # (line, reason)

    @property
    def ok(self) -> bool:
        return not self.rejected


class ImportService:
    def __init__(self, expenses: ExpenseRepository, categories: CategoryRepository) -> None:
        self.expenses = expenses
        self.categories = categories

    def parse(self, text: str, default_category: str = "uncategorized",
              spending_is_positive: bool = False) -> ImportReport:
        reader = csv.DictReader(io.StringIO(text))
        columns = {c.strip().lower() for c in reader.fieldnames or []}
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValidationError(f"CSV is missing columns: {', '.join(sorted(missing))}")
        report = ImportReport()
        for row in reader:
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            line = reader.line_num
            try:
                cents = parse_amount(row["amount"])
                if not spending_is_positive:
                    cents = -cents
                category = (row.get("category") or default_category).lower()
                if not self.categories.exists(category):
                    raise ValidationError(f"unknown category '{category}'")
                report.imported.append(Expense(
                    id=0,
                    date=parse_date(row["date"]),
                    amount_cents=cents,
                    category=category,
                    merchant=" ".join(row["merchant"].split()),
                    note=row.get("note", ""),
                ))
            except SpendwiseError as exc:
                report.rejected.append((line, str(exc)))
        return report

    def run(self, text: str, dry_run: bool = False, **options) -> ImportReport:
        report = self.parse(text, **options)
        if report.imported and not dry_run:
            report.imported = self.expenses.add_many(report.imported)
        return report
