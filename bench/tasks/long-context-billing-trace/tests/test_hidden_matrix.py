"""Proration and discount combinations against an independent implementation of the
billing policy, plus guards on the paths that were already right."""

import calendar
import datetime as dt
import itertools
from fractions import Fraction

import pytest

from billkit.context import AppContext
from billkit.services import InvoiceService

PLANS = {
    "starter": {"name": "Starter", "price": 1900, "included": 10000, "rate": 50},
    "pro": {"name": "Pro", "price": 4900, "included": 50000, "rate": 40},
    "business": {"name": "Business", "price": 9900, "included": 200000, "rate": 30},
}
COUPONS = {
    "WELCOME20": ("percent", 20, dt.date(2024, 6, 30)),
    "FLAT10": ("amount", 1000, None),
    "HALF": ("percent", 50, None),
    "OLD15": ("percent", 15, dt.date(2023, 5, 31)),
}
TIERS = {"none": 0, "silver": 5, "gold": 10, "platinum": 15}
TAX = {"DE": Fraction(19), "FR": Fraction(20), "NL": Fraction(21), "GB": Fraction(20),
       "CH": Fraction(81, 10), "US": Fraction(0)}


def half_up(value):
    value = Fraction(value)
    return (value + Fraction(1, 2)).__floor__()


# --- reference implementation of the billing policy -------------------------------------

def reference(customer, subs, month, calls=0, one_offs=()):
    """(charge line amounts, [(discount key, cents)], written off, tax, total)."""
    year, mon = month
    dim = calendar.monthrange(year, mon)[1]
    first, last = dt.date(year, mon, 1), dt.date(year, mon, dim)
    sub_amounts, usage_amounts, active = [], [], []
    for sub in subs:
        start = dt.date.fromisoformat(sub["start"])
        end = dt.date.fromisoformat(sub["end"]) if sub.get("end") else None
        changes = sorted(sub.get("changes", []), key=lambda c: c["date"])
        days = []
        day = first
        while day <= last:
            if start <= day and (end is None or day <= end):
                plan, seats = sub["plan"], sub["seats"]
                for change in changes:
                    if dt.date.fromisoformat(change["date"]) <= day:
                        plan, seats = change.get("plan", plan), change.get("seats", seats)
                days.append((day, plan, seats))
            day += dt.timedelta(days=1)
        if not days:
            continue
        active.append(sub)
        runs = [list(g) for _, g in itertools.groupby(days, key=lambda d: (d[1], d[2]))]
        for run in runs:
            plan, seats = run[0][1], run[0][2]
            fee = PLANS[plan]["price"] * seats
            if len(run) == dim:
                sub_amounts.append(fee)
            else:
                sub_amounts.append(half_up(Fraction(fee * len(run), dim)))
        if len(active) == 1:
            end_plan = PLANS[runs[-1][0][1]]
            over = calls - end_plan["included"]
            if over > 0:
                usage_amounts.append(-(-over // 1000) * end_plan["rate"])
    one_off_amounts = [amount for _, _, amount in one_offs]
    sub_total, usage_total = sum(sub_amounts), sum(usage_amounts)
    subtotal = sub_total + usage_total + sum(one_off_amounts)

    discounts = []
    coupon = next((COUPONS[s["coupon"]] for s in active if s.get("coupon")
                   and (COUPONS[s["coupon"]][2] is None or first <= COUPONS[s["coupon"]][2])), None)
    coupon_cents = 0
    if coupon is not None and sub_total > 0:
        kind, value, _ = coupon
        coupon_cents = half_up(Fraction(sub_total * value, 100)) if kind == "percent" else min(value, sub_total)
        if coupon_cents:
            discounts.append(("coupon", coupon_cents))
    rate = TIERS[customer["tier"]]
    if rate:
        loyalty = half_up(Fraction(max(0, sub_total + usage_total - coupon_cents) * rate, 100))
        if loyalty:
            discounts.append(("loyalty", loyalty))
    net = subtotal - sum(cents for _, cents in discounts)
    written_off = net if 0 < net < 50 else 0
    net -= written_off
    tax = 0 if customer.get("tax_exempt") else half_up(max(0, net) * TAX[customer["country"]] / 100)
    return sub_amounts + usage_amounts + one_off_amounts, discounts, written_off, tax, net + tax


def actual(invoice):
    return ([line.amount_cents for line in invoice.lines], [(d.key, d.amount_cents) for d in invoice.discounts],
            invoice.written_off_cents, invoice.tax_cents, invoice.total_cents)


# --- scenarios ---------------------------------------------------------------------------

def timing(name, year, mon):
    def day(n):
        return dt.date(year, mon, n).isoformat()

    base = {"plan": "pro", "seats": 2, "start": "2022-06-01"}
    return {
        "full": base,
        "upgrade": {**base, "changes": [{"date": day(15), "plan": "business"}]},
        "downgrade_seats": {**base, "seats": 6, "changes": [{"date": day(10), "seats": 3}]},
        "start": {**base, "start": day(12)},
        "end": {**base, "end": day(20)},
        "start_change_end": {**base, "start": day(5), "end": day(24),
                             "changes": [{"date": day(11), "plan": "business", "seats": 1}]},
        "second_day": {**base, "start": day(2)},
        "last_day_change": {**base, "changes": [{"date": day(calendar.monthrange(year, mon)[1]),
                                                 "plan": "starter"}]},
    }[name]


MONTHS = [(2023, 2), (2024, 2), (2024, 4), (2024, 3)]
TIMINGS = ["full", "upgrade", "downgrade_seats", "start", "end", "start_change_end", "second_day",
           "last_day_change"]
COUNTRIES = [("DE", False), ("CH", False), ("GB", False), ("US", False), ("FR", True)]
COMBOS = list(itertools.product(TIERS, [None, "WELCOME20", "FLAT10", "HALF"]))


def scenario(name, year, mon, combos):
    customers, subs, usage, charges, expected_args = [], [], [], [], {}
    for index, (tier, coupon) in enumerate(combos):
        cid = f"c-{index:02d}"
        country, exempt = COUNTRIES[index % len(COUNTRIES)]
        customer = {"id": cid, "name": f"Customer {index}", "country": country, "tier": tier, "tax_exempt": exempt}
        sub = {"id": f"s-{index:02d}", "customer": cid, **timing(name, year, mon)}
        if coupon:
            sub["coupon"] = coupon
        calls = [0, 57300, 50000, 50001, 123456][index % 5]
        one_offs = [("Setup", dt.date(year, mon, 3), 2500)] if index % 3 == 0 else []
        customers.append(customer)
        subs.append(sub)
        if calls:
            usage.append({"customer": cid, "date": dt.date(year, mon, 7).isoformat(), "calls": calls})
        charges += [{"customer": cid, "date": d.isoformat(), "description": desc, "amount_cents": amt}
                    for desc, d, amt in one_offs]
        expected_args[cid] = (customer, [sub], (year, mon), calls, one_offs)
    return {"customers": customers, "subscriptions": subs, "usage": usage, "charges": charges}, expected_args


def run_scenario(billing, name, year, mon, combos):
    data, expected_args = scenario(name, year, mon, combos)
    billing.customers = data["customers"]
    billing.subscriptions = data["subscriptions"]
    billing.usage = data["usage"]
    billing.charges = data["charges"]
    billing.write()
    service = InvoiceService(AppContext.for_data_dir(billing.root))
    month = f"{year:04d}-{mon:02d}"
    problems = []
    for cid, args in expected_args.items():
        got = actual(service.build(cid, month))
        want = reference(*args)
        if got != want:
            customer = args[0]
            problems.append(f"{cid} tier={customer['tier']} coupon={args[1][0].get('coupon')}: got {got}, want {want}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name", TIMINGS)
@pytest.mark.parametrize("month", MONTHS, ids=lambda m: f"{m[0]}-{m[1]:02d}")
def test_hidden_matrix(billing, name, month):
    run_scenario(billing, name, *month, COMBOS)


@pytest.mark.parametrize("month", MONTHS, ids=lambda m: f"{m[0]}-{m[1]:02d}")
def test_hidden_guard_full_month_single_discounts(billing, month):
    # Whole months with at most one kind of discount were always right.
    combos = [(tier, coupon) for tier, coupon in COMBOS if tier == "none" or coupon is None]
    run_scenario(billing, "full", *month, combos)


def test_hidden_two_subscriptions_one_coupon_one_loyalty(billing):
    billing.customer("c-a", "DE", "gold")
    billing.subscription("s1", "c-a", "starter", seats=2)
    billing.subscription("s2", "c-a", "pro", seats=1, coupon="WELCOME20", start="2024-04-16")
    inv = billing.invoice("c-a", "2024-04")
    # 3800 + 4900 * 15/30 = 3800 + 2450; coupon 20% of 6250 = 1250; loyalty 10% of 5000 = 500
    assert [line.amount_cents for line in inv.lines] == [3800, 2450]
    assert [(d.key, d.amount_cents) for d in inv.discounts] == [("coupon", 1250), ("loyalty", 500)]
    assert inv.total_cents == 4500 + 855


def test_hidden_platinum_with_amount_coupon_in_31_day_month(billing):
    billing.customer("c-a", "NL", "platinum")
    billing.subscription("s1", "c-a", "business", seats=3, coupon="FLAT10", start="2024-01-02")
    billing.calls("c-a", "2024-01-20", 230000)
    inv = billing.invoice("c-a", "2024-01")
    # 29700 * 30/31 = 28741.94 -> 28742; usage 30 x 30 = 900; coupon 1000;
    # loyalty 15% of (28742 + 900 - 1000) = 4296.3 -> 4296
    assert [line.amount_cents for line in inv.lines] == [28742, 900]
    assert [(d.key, d.amount_cents) for d in inv.discounts] == [("coupon", 1000), ("loyalty", 4296)]
    assert inv.tax_cents == 5113  # 21% of 24346 = 5112.66
    assert inv.total_cents == 24346 + 5113


def test_hidden_loyalty_line_text_with_coupon(billing):
    billing.customer("c-a", "GB", "silver").subscription("s1", "c-a", "pro", seats=2, coupon="HALF")
    code, out, _ = billing.cli("invoice", "c-a", "--month", "2024-03")
    assert code == 0
    lines = out.splitlines()
    assert "Discount: coupon HALF (50%)                                       -49.00" in lines
    assert "Discount: loyalty silver (5%)                                      -2.45" in lines
    assert sum(1 for line in lines if "loyalty" in line) == 1
    assert lines[-1] == "Total                                                              55.86"


# --- guards on unaffected behaviour -------------------------------------------------------

def test_hidden_guard_mrr_uses_full_fees(billing):
    billing.customer("c-a", "DE", "gold").subscription("s1", "c-a", "pro", seats=3, coupon="WELCOME20",
                                                       changes=[{"date": "2024-02-15", "plan": "business"}])
    code, out, _ = billing.cli("mrr", "--month", "2024-02")
    assert code == 0
    assert out.splitlines()[2] == "s1            c-a       pro       3  147.00  -29.40  117.60"
    code, out, _ = billing.cli("mrr", "--month", "2024-03")
    assert out.splitlines()[-1] == "MRR 237.60"


def test_hidden_guard_payment_terms(billing):
    billing.customer("c-a", "US").subscription("s1", "c-a", "starter", seats=1, start="2024-01-01")
    code, out, _ = billing.cli("balance", "c-a", "--through", "2024-02")
    assert code == 0
    assert out.splitlines()[2:4] == [
        "INV-2024-01-001  2024-02-01  2024-03-02  19.00  19.00",
        "INV-2024-02-001  2024-03-01  2024-03-31  19.00  19.00",
    ]


def test_hidden_guard_write_off_and_usage_only(billing):
    billing.customer("c-a", "DE", "gold")
    billing.subscription("s1", "c-a", "starter", seats=1, start="2023-01-01", end="2024-01-31")
    billing.charge("c-a", "2024-02-05", "Card fee", 30)
    inv = billing.invoice("c-a", "2024-02")
    assert (inv.written_off_cents, inv.total_cents, inv.discounts) == (30, 0, [])


def test_hidden_guard_segments_and_descriptions(billing):
    billing.customer("c-a", "US")
    billing.subscription("s1", "c-a", "pro", seats=2, start="2024-04-05",
                         changes=[{"date": "2024-04-11", "plan": "business", "seats": 1}])
    inv = billing.invoice("c-a", "2024-04")
    assert [line.description for line in inv.lines] == [
        "Pro plan, 2 seats (2024-04-05 to 2024-04-10)",
        "Business plan, 1 seat (2024-04-11 to 2024-04-30)",
    ]
    assert [line.amount_cents for line in inv.lines] == [1960, 6600]  # 9800*6/30, 9900*20/30
