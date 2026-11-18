"""Adding and listing expenses."""

from __future__ import annotations

from dataclasses import replace

from spendwise.models.expense import Expense
from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.services.filters import ExpenseFilter
from spendwise.utils.amounts import parse_amount
from spendwise.utils.dates import parse_date
from spendwise.utils.errors import ValidationError

SORT_KEYS = {
    "date": lambda e: (e.date, e.id),
    "amount": lambda e: (-e.amount_cents, e.date, e.id),
    "merchant": lambda e: (e.merchant.lower(), e.date, e.id),
}


def normalize_tags(tags) -> tuple[str, ...]:
    """Lower-case, strip, drop empties and duplicates, keep first-seen order."""
    seen: list[str] = []
    for tag in tags or ():
        for part in str(tag).split(","):
            clean = part.strip().lower()
            if clean and clean not in seen:
                seen.append(clean)
    return tuple(seen)


class ExpenseService:
    def __init__(self, expenses: ExpenseRepository, categories: CategoryRepository) -> None:
        self.expenses = expenses
        self.categories = categories

    def add_expense(
        self,
        date: str,
        amount: str,
        category: str,
        merchant: str,
        note: str = "",
        tags=(),
    ) -> Expense:
        category = (category or "").strip().lower()
        if not self.categories.exists(category):
            known = ", ".join(self.categories.ids())
            raise ValidationError(f"unknown category '{category}' (known: {known})")
        expense = Expense(
            id=0,
            date=parse_date(date),
            amount_cents=parse_amount(amount),
            category=category,
            merchant=" ".join((merchant or "").split()),
            note=(note or "").strip(),
            tags=normalize_tags(tags),
        )
        return self.expenses.add(expense)

    def list_expenses(
        self,
        flt: ExpenseFilter | None = None,
        sort: str = "date",
        limit: int | None = None,
    ) -> list[Expense]:
        if sort not in SORT_KEYS:
            raise ValidationError(f"cannot sort by '{sort}'")
        if limit is not None and limit < 1:
            raise ValidationError("--limit must be at least 1")
        items = (flt or ExpenseFilter()).apply(self.expenses.all())
        items.sort(key=SORT_KEYS[sort])
        return items[:limit] if limit else items

    def update_expense(
        self,
        expense_id: int,
        amount: str | None = None,
        merchant: str | None = None,
        category: str | None = None,
        date: str | None = None,
        note: str | None = None,
        tags=None,
    ) -> Expense:
        """Change the given fields of an expense; ``None`` leaves a field as it is."""
        current = self.expenses.get(expense_id)
        changes = {}
        if amount is not None:
            changes["amount_cents"] = parse_amount(amount)
        if merchant is not None:
            changes["merchant"] = " ".join(merchant.split())
        if category is not None:
            category = category.strip().lower()
            if not self.categories.exists(category):
                raise ValidationError(f"unknown category '{category}'")
            changes["category"] = category
        if date is not None:
            changes["date"] = parse_date(date)
        if note is not None:
            changes["note"] = note.strip()
        if tags is not None:
            changes["tags"] = normalize_tags(tags)
        if not changes:
            raise ValidationError("nothing to change: pass at least one option")
        updated = replace(current, **changes)
        self.expenses.replace(updated)
        return updated

    def delete_expense(self, expense_id: int) -> Expense:
        expense = self.expenses.get(expense_id)
        self.expenses.delete(expense_id)
        return expense

    def total_cents(self, flt: ExpenseFilter | None = None) -> int:
        return sum(e.amount_cents for e in (flt or ExpenseFilter()).apply(self.expenses.all()))
