"""Pricing steps. Each step looks at the invoice built so far and may add a discount."""

from ..money import percent_of
from .coupons import coupon_discount


class PricingStep:
    name = "step"

    def apply(self, invoice, pricing):
        raise NotImplementedError


class CouponStep(PricingStep):
    """The coupon applies to the subscription lines only (not usage, not one-off charges)."""

    name = "coupon"

    def apply(self, invoice, pricing):
        coupon = pricing.coupon
        if coupon is None:
            return
        amount = coupon_discount(coupon, invoice.amount_for("subscription"))
        invoice.coupon_code = coupon.code
        invoice.add_discount("coupon", coupon.describe(), amount)


class LoyaltyStep(PricingStep):
    """Tier customers get their tier percentage off the recurring charges (subscription and
    usage lines), counted after the coupon."""

    name = "loyalty"

    def apply(self, invoice, pricing):
        customer = pricing.customer
        rate = pricing.loyalty.rate_for(customer.tier)
        if not rate:
            return
        base = invoice.amount_after_coupon("subscription", "usage")
        invoice.add_discount("loyalty", pricing.loyalty.describe(customer.tier), percent_of(base, rate))
