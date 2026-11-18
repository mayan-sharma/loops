"""Consistency checks over the data directory (``billkit check``)."""

from .errors import BillkitError


def check_data(ctx):
    """Problems found, as human-readable strings (empty when everything is consistent)."""
    problems = []
    try:
        customers = ctx.customers.all()
        subscriptions = ctx.subscriptions.all()
        plans = {p.code for p in ctx.plans.all()}
    except BillkitError as exc:
        return [str(exc)]

    ids = [c.id for c in customers]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"duplicate customer id {dup}")
    known = set(ids)

    for sub in subscriptions:
        if sub.customer not in known:
            problems.append(f"subscription {sub.id}: unknown customer {sub.customer}")
        for code in [sub.plan, *(c.plan for c in sub.changes)]:
            if code not in plans:
                problems.append(f"subscription {sub.id}: unknown plan {code}")
        if sub.coupon and ctx.coupons.find(sub.coupon) is None:
            problems.append(f"subscription {sub.id}: unknown coupon {sub.coupon}")
        for change in sub.changes:
            if change.date < sub.start or (sub.end is not None and change.date > sub.end):
                problems.append(f"subscription {sub.id}: change on {change.date} is outside the subscription")

    for record in ctx.usage.all():
        if record.customer not in known:
            problems.append(f"usage on {record.date}: unknown customer {record.customer}")
    for payment in ctx.payments.all():
        if payment.customer not in known:
            problems.append(f"payment on {payment.date}: unknown customer {payment.customer}")
    for charge in ctx.charges.all():
        if charge.customer not in known:
            problems.append(f"charge on {charge.date}: unknown customer {charge.customer}")

    for customer in customers:
        if not customer.tax_exempt and not ctx.tax_rates.known(customer.country):
            problems.append(f"customer {customer.id}: no tax rate for {customer.country}")
    return problems
