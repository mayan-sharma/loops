"""Adjustments applied after pricing and before tax.

Each adjustment is a function ``(ctx, invoice, pricing)`` that may change discounts or
write-offs on the invoice. They run in the order of ``ADJUSTMENTS``.

(The BILL-311 "promotional tier benefit" adjustment was removed: the pricing pipeline's
LoyaltyStep already gives couponed orders their tier discount, so it was applied twice.)
"""


def small_balance_write_off(ctx, invoice, pricing):
    """FIN-88: a positive balance below the threshold is not worth collecting."""
    balance = invoice.net_cents
    if 0 < balance < ctx.settings.small_balance_cents:
        invoice.written_off_cents = balance
        invoice.notes.append("Small balance written off")


ADJUSTMENTS = [small_balance_write_off]


def apply_adjustments(ctx, invoice, pricing, adjustments=None):
    for adjustment in ADJUSTMENTS if adjustments is None else adjustments:
        adjustment(ctx, invoice, pricing)
    return invoice
