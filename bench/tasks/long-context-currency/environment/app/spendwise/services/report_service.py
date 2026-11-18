"""Building the grouped spending report.

The service works purely in USD cents; presentation (symbols, separators, column
layout) is the formatter's job.
"""

from __future__ import annotations

from collections import defaultdict

from spendwise.models.expense import Expense
from spendwise.models.report import GROUPINGS, Report, ReportRow
from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.services.filters import ExpenseFilter
from spendwise.utils.errors import ValidationError

OTHER_LABEL = "Other"


def share_of(amount_cents: int, total_cents: int) -> float:
    """Percentage of the total, rounded to one decimal place."""
    if total_cents == 0:
        return 0.0
    return round(amount_cents / total_cents * 100, 1)


class ReportService:
    def __init__(self, expenses: ExpenseRepository, categories: CategoryRepository) -> None:
        self.expenses = expenses
        self.categories = categories

    def _label(self, expense: Expense, group_by: str) -> str:
        if group_by == "category":
            return self.categories.name_for(expense.category)
        if group_by == "month":
            return expense.month
        return expense.merchant

    def _group(self, items: list[Expense], group_by: str) -> dict[str, list[Expense]]:
        groups: dict[str, list[Expense]] = defaultdict(list)
        for expense in items:
            groups[self._label(expense, group_by)].append(expense)
        return groups

    @staticmethod
    def _order(rows: list[ReportRow], group_by: str) -> list[ReportRow]:
        if group_by == "month":
            return sorted(rows, key=lambda r: r.label)
        return sorted(rows, key=lambda r: (-r.amount_cents, r.label.lower()))

    def build_report(
        self,
        flt: ExpenseFilter | None = None,
        group_by: str = "category",
        top: int | None = None,
    ) -> Report | None:
        """Group the matching expenses. Returns None when nothing matches.

        With ``top``, only the ``top`` largest groups are kept and the rest are folded
        into a single "Other" row (never for the month grouping, where order matters).
        """
        if group_by not in GROUPINGS:
            raise ValidationError(f"cannot group by '{group_by}' (use {', '.join(GROUPINGS)})")
        if top is not None and top < 1:
            raise ValidationError("--top must be at least 1")
        flt = flt or ExpenseFilter()
        items = flt.apply(self.expenses.all())
        if not items:
            return None

        total = sum(e.amount_cents for e in items)
        refunds = sum(e.amount_cents for e in items if e.is_refund)
        rows = [
            ReportRow(label, len(group), sum(e.amount_cents for e in group),
                      share_of(sum(e.amount_cents for e in group), total))
            for label, group in self._group(items, group_by).items()
        ]
        rows = self._order(rows, group_by)

        if top is not None and group_by != "month" and len(rows) > top:
            kept, folded = rows[:top], rows[top:]
            other_cents = sum(r.amount_cents for r in folded)
            kept.append(ReportRow(OTHER_LABEL, sum(r.count for r in folded), other_cents,
                                  share_of(other_cents, total)))
            rows = kept

        start = flt.dates.start or min(e.date for e in items)
        end = flt.dates.end or max(e.date for e in items)
        return Report(
            start=start,
            end=end,
            group_by=group_by,
            rows=rows,
            total_count=len(items),
            total_cents=total,
            refunds_cents=refunds,
        )
