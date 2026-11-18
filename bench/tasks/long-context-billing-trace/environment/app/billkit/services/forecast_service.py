"""Monthly recurring revenue (MRR): what the subscriptions active on the first of a month
are worth per month, at full monthly fees after their coupons (before loyalty and tax)."""

from dataclasses import dataclass

from ..billing import monthly_fee
from ..dates import month_bounds, parse_month
from ..pricing import coupon_discount


@dataclass(frozen=True)
class MrrRow:
    subscription_id: str
    customer_id: str
    plan: str
    seats: int
    fee_cents: int
    coupon_cents: int

    @property
    def mrr_cents(self):
        return self.fee_cents - self.coupon_cents


class ForecastService:
    def __init__(self, ctx):
        self.ctx = ctx

    def mrr(self, month_text):
        year, month = parse_month(month_text)
        first, _ = month_bounds(year, month)
        rows = []
        for sub in self.ctx.subscriptions.all():
            if not sub.active_on(first):
                continue
            code, seats = sub.state_on(first)
            fee = monthly_fee(self.ctx.plans.get(code), seats)
            coupon = self.ctx.coupons.find(sub.coupon) if sub.coupon else None
            off = coupon_discount(coupon, fee) if coupon is not None and coupon.valid_for(first) else 0
            rows.append(MrrRow(sub.id, sub.customer, code, seats, fee, off))
        return rows
