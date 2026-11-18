"""Payment reminders for overdue invoices."""

from dataclasses import dataclass

from ..dates import month_label
from .balance_service import BalanceService


@dataclass(frozen=True)
class Reminder:
    customer_id: str
    number: str
    open_cents: int
    days_overdue: int

    @property
    def level(self):
        """1: friendly reminder, 2: second notice (over 14 days), 3: final notice (over 45 days)."""
        if self.days_overdue > 45:
            return 3
        if self.days_overdue > 14:
            return 2
        return 1


class DunningService:
    def __init__(self, ctx, balances=None):
        self.ctx = ctx
        self.balances = balances or BalanceService(ctx)

    def reminders(self, as_of):
        """Every invoice still open on ``as_of`` whose due date has passed, by customer."""
        through = month_label(as_of.year, as_of.month)
        result = []
        for customer in self.ctx.customers.all():
            items, _ = self.balances.open_items(customer.id, through, as_of)
            for item in items:
                if item.open_cents > 0 and item.due < as_of:
                    result.append(Reminder(customer.id, item.number, item.open_cents, (as_of - item.due).days))
        return result
