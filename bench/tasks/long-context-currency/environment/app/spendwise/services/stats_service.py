"""Quick statistics over a set of expenses (the `stats` command)."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from dataclasses import dataclass

from spendwise.models.expense import Expense
from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.services.filters import ExpenseFilter


@dataclass(frozen=True)
class Stats:
    count: int
    first_day: dt.date
    last_day: dt.date
    total_cents: int
    largest: Expense
    busiest_merchant: str
    busiest_merchant_visits: int
    busiest_weekday: str
    refund_count: int

    @property
    def days(self) -> int:
        return (self.last_day - self.first_day).days + 1

    @property
    def per_day_cents(self) -> int:
        return round(self.total_cents / self.days)

    @property
    def average_cents(self) -> int:
        return round(self.total_cents / self.count)


class StatsService:
    def __init__(self, expenses: ExpenseRepository, categories: CategoryRepository) -> None:
        self.expenses = expenses
        self.categories = categories

    def compute(self, flt: ExpenseFilter | None = None) -> Stats | None:
        flt = flt or ExpenseFilter()
        items = flt.apply(self.expenses.all())
        if not items:
            return None
        spending = [e for e in items if not e.is_refund] or items
        merchants = Counter(e.merchant for e in spending)
        # most_common keeps insertion order for ties; prefer the alphabetically first.
        top_visits = max(merchants.values())
        busiest = sorted(m for m, n in merchants.items() if n == top_visits)[0]
        weekdays = Counter(e.date.strftime("%A") for e in spending)
        top_days = max(weekdays.values())
        order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        busiest_day = next(d for d in order if weekdays.get(d) == top_days)
        return Stats(
            count=len(items),
            first_day=flt.dates.start or items[0].date,
            last_day=flt.dates.end or items[-1].date,
            total_cents=sum(e.amount_cents for e in items),
            largest=max(spending, key=lambda e: (e.amount_cents, -e.id)),
            busiest_merchant=busiest,
            busiest_merchant_visits=top_visits,
            busiest_weekday=busiest_day,
            refund_count=sum(1 for e in items if e.is_refund),
        )
