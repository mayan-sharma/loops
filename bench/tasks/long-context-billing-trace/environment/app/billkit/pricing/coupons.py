"""Which coupon an invoice gets, and how much it takes off."""

from ..money import percent_of


def resolve_coupon(ctx, subscriptions, month_start):
    """The coupon for this billing month: the first subscription (in data order) that
    carries a coupon code which exists and is still valid. None if there is none."""
    for subscription in subscriptions:
        if not subscription.coupon:
            continue
        coupon = ctx.coupons.find(subscription.coupon)
        if coupon is not None and coupon.valid_for(month_start):
            return coupon
    return None


def coupon_discount(coupon, base_cents):
    """Cents off ``base_cents``: a percentage of it, or a fixed amount capped at it."""
    if base_cents <= 0:
        return 0
    if coupon.kind == "percent":
        return percent_of(base_cents, coupon.value)
    return min(coupon.value, base_cents)
