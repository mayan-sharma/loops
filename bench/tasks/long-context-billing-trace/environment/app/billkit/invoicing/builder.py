"""Builds one customer's invoice for one billing month.

Order of work:

1. charge lines: subscription fees (prorated per segment), API usage over the plan,
   one-off charges;
2. the pricing pipeline (coupon, then loyalty);
3. adjustments (see ``adjustments.py``);
4. tax on the net amount.
"""

from ..billing import active_subscriptions, one_off_lines, subscription_lines, usage_lines
from ..dates import month_bounds
from ..models import Invoice
from ..pricing import PricingInput, PricingPipeline, resolve_coupon
from .adjustments import apply_adjustments
from .tax import apply_tax


class InvoiceBuilder:
    def __init__(self, ctx, pipeline=None):
        self.ctx = ctx
        self.pipeline = pipeline or PricingPipeline()

    def charge_lines(self, customer, year, month):
        subscriptions = self.ctx.subscriptions.for_customer(customer.id)
        active = active_subscriptions(subscriptions, year, month)
        lines = subscription_lines(self.ctx, active, year, month)
        lines += usage_lines(self.ctx, customer, active, year, month)
        lines += one_off_lines(self.ctx, customer, year, month)
        return active, lines

    def build(self, customer, year, month, number):
        active, lines = self.charge_lines(customer, year, month)
        invoice = Invoice(number=number, customer=customer, year=year, month=month,
                          currency=self.ctx.settings.currency, lines=lines)
        coupon = resolve_coupon(self.ctx, active, month_bounds(year, month)[0])
        pricing = PricingInput(customer=customer, coupon=coupon, loyalty=self.ctx.loyalty)
        self.pipeline.run(invoice, pricing)
        apply_adjustments(self.ctx, invoice, pricing)
        apply_tax(self.ctx, invoice)
        return invoice
