"""Invoice lines for subscription fees."""

from ..models import InvoiceLine
from .proration import segment_charge
from .segments import service_segments


def describe_segment(plan, segment):
    seats = "1 seat" if segment.seats == 1 else f"{segment.seats} seats"
    return f"{plan.name} plan, {seats} ({segment.first.isoformat()} to {segment.last.isoformat()})"


def subscription_lines(ctx, subscriptions, year, month):
    """One line per service segment of every subscription, in data order then date order."""
    lines = []
    for subscription in subscriptions:
        for segment in service_segments(subscription, year, month):
            plan = ctx.plans.get(segment.plan)
            lines.append(InvoiceLine("subscription", describe_segment(plan, segment),
                                     segment_charge(plan, segment, year, month)))
    return lines


def active_subscriptions(subscriptions, year, month):
    """The subscriptions with at least one day of service in the month."""
    return [s for s in subscriptions if service_segments(s, year, month)]
