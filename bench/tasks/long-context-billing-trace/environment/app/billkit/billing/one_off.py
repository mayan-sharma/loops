"""One-off charges booked in the billing month."""

from ..dates import month_bounds
from ..models import InvoiceLine


def one_off_lines(ctx, customer, year, month):
    first, last = month_bounds(year, month)
    charges = sorted(ctx.charges.between(customer.id, first, last), key=lambda c: c.date)
    return [InvoiceLine("one_off", f"{c.description} ({c.date.isoformat()})", c.amount_cents) for c in charges]
