"""Metered API usage above the plan's allowance."""

from ..dates import month_bounds
from ..models import InvoiceLine
from .segments import service_segments

BLOCK = 1000


def allowance(ctx, subscription, year, month):
    """``(included calls, cents per started 1,000 over)`` from the plan in effect on the
    subscription's last day of service in the month."""
    segments = service_segments(subscription, year, month)
    plan = ctx.plans.get(segments[-1].plan)
    return plan.included_calls, plan.overage_per_1000_cents


def usage_lines(ctx, customer, active, year, month):
    """At most one line: calls over the allowance of the customer's first active
    subscription, billed per started block of 1,000 calls."""
    if not active:
        return []
    first, last = month_bounds(year, month)
    calls = ctx.usage.calls_between(customer.id, first, last)
    included, rate = allowance(ctx, active[0], year, month)
    over = calls - included
    if over <= 0 or rate <= 0:
        return []
    blocks = -(-over // BLOCK)
    return [InvoiceLine("usage", f"API calls over plan: {over:,} ({blocks} x 1,000)", blocks * rate)]
