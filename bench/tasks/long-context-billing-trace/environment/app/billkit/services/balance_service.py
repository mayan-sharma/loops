"""Customer balances: invoices issued minus payments received.

An invoice for month M is issued on the first day of the following month and is due
``PAYMENT_TERMS_DAYS`` days after that. Payments settle the oldest open invoice first.
"""

import datetime as dt
from dataclasses import dataclass

from ..dates import month_bounds, month_label, parse_month
from .invoice_service import InvoiceService
from .statement_service import iter_months

#: Net payment terms (days after the issue date).
PAYMENT_TERMS_DAYS = 30


@dataclass
class OpenItem:
    number: str
    month: str
    issued: dt.date
    due: dt.date
    total_cents: int
    open_cents: int


def issue_date(year, month):
    return month_bounds(year, month)[1] + dt.timedelta(days=1)


class BalanceService:
    def __init__(self, ctx, invoices=None):
        self.ctx = ctx
        self.invoices = invoices or InvoiceService(ctx)

    def first_month(self, customer_id):
        starts = [s.start for s in self.ctx.subscriptions.for_customer(customer_id)]
        starts += [c.date for c in self.ctx.charges.all() if c.customer == customer_id]
        if not starts:
            return None
        first = min(starts)
        return first.year, first.month

    def open_items(self, customer_id, through_month, as_of=None):
        """Invoices up to ``through_month`` with what is still open after the payments
        received by ``as_of`` (default: any date), oldest first."""
        self.ctx.customers.get(customer_id)
        first = self.first_month(customer_id)
        last = parse_month(through_month)
        items = []
        if first is not None:
            for year, month in iter_months(first, last):
                invoice = self.invoices.build(customer_id, month_label(year, month))
                if invoice is None or invoice.total_cents <= 0:
                    continue
                issued = issue_date(year, month)
                items.append(OpenItem(invoice.number, month_label(year, month), issued,
                                      issued + dt.timedelta(days=PAYMENT_TERMS_DAYS),
                                      invoice.total_cents, invoice.total_cents))
        credit = sum(p.amount_cents for p in self.ctx.payments.for_customer(customer_id, as_of))
        for item in items:
            settled = min(credit, item.open_cents)
            item.open_cents -= settled
            credit -= settled
        return items, credit

    def balance(self, customer_id, through_month, as_of=None):
        """Open amount (negative when the customer has paid more than invoiced)."""
        items, unapplied = self.open_items(customer_id, through_month, as_of)
        return sum(item.open_cents for item in items) - unapplied
