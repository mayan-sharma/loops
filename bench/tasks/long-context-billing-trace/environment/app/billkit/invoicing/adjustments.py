"""Adjustments applied after pricing and before tax.

Each adjustment is a function ``(ctx, invoice, pricing)`` that may change discounts or
write-offs on the invoice. They run in the order of ``ADJUSTMENTS``.
"""

from ..money import percent_of


def promotional_tier_benefit(ctx, invoice, pricing):
    """BILL-311: promotional (couponed) orders keep the customer's tier benefit.

    Tier customers redeeming a coupon get their tier percentage of the couponed
    subscription fees, booked on the loyalty discount line.
    """
    customer = pricing.customer
    if not invoice.coupon_code or not customer.has_tier:
        return
    rate = ctx.loyalty.rate_for(customer.tier)
    benefit = percent_of(invoice.amount_after_coupon("subscription"), rate)
    invoice.add_to_discount("loyalty", ctx.loyalty.describe(customer.tier), benefit)


def small_balance_write_off(ctx, invoice, pricing):
    """FIN-88: a positive balance below the threshold is not worth collecting."""
    balance = invoice.net_cents
    if 0 < balance < ctx.settings.small_balance_cents:
        invoice.written_off_cents = balance
        invoice.notes.append("Small balance written off")


ADJUSTMENTS = [promotional_tier_benefit, small_balance_write_off]


def apply_adjustments(ctx, invoice, pricing, adjustments=None):
    for adjustment in ADJUSTMENTS if adjustments is None else adjustments:
        adjustment(ctx, invoice, pricing)
    return invoice
