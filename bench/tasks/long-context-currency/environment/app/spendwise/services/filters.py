"""Selecting expenses: date ranges and the filter used by list/report/export."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from spendwise.models.expense import Expense
from spendwise.utils.dates import parse_month, parse_optional_date
from spendwise.utils.errors import ValidationError


@dataclass(frozen=True)
class DateRange:
    """An inclusive date range; either end may be open (None)."""

    start: dt.date | None = None
    end: dt.date | None = None

    def __post_init__(self) -> None:
        if self.start and self.end and self.start > self.end:
            raise ValidationError(
                f"--from {self.start.isoformat()} is after --to {self.end.isoformat()}"
            )

    @classmethod
    def from_strings(cls, start: str | None, end: str | None) -> "DateRange":
        return cls(parse_optional_date(start), parse_optional_date(end))

    @classmethod
    def for_month(cls, month: str) -> "DateRange":
        first, last = parse_month(month)
        return cls(first, last)

    def contains(self, day: dt.date) -> bool:
        if self.start and day < self.start:
            return False
        if self.end and day > self.end:
            return False
        return True

    @property
    def is_open(self) -> bool:
        return self.start is None and self.end is None


@dataclass(frozen=True)
class ExpenseFilter:
    dates: DateRange = DateRange()
    category: str | None = None
    merchant: str | None = None  # case-insensitive substring
    tag: str | None = None
    include_refunds: bool = True

    def matches(self, expense: Expense) -> bool:
        if not self.dates.contains(expense.date):
            return False
        if self.category and expense.category != self.category:
            return False
        if self.merchant and self.merchant.lower() not in expense.merchant.lower():
            return False
        if self.tag and not expense.has_tag(self.tag):
            return False
        if not self.include_refunds and expense.is_refund:
            return False
        return True

    def apply(self, expenses):
        return [e for e in expenses if self.matches(e)]

    def describe(self) -> str:
        """Human-readable summary, used in empty-result messages."""
        parts = []
        if self.dates.start:
            parts.append(f"from {self.dates.start.isoformat()}")
        if self.dates.end:
            parts.append(f"to {self.dates.end.isoformat()}")
        if self.category:
            parts.append(f"category {self.category}")
        if self.merchant:
            parts.append(f"merchant ~ '{self.merchant}'")
        if self.tag:
            parts.append(f"tag {self.tag}")
        return ", ".join(parts) if parts else "all expenses"
