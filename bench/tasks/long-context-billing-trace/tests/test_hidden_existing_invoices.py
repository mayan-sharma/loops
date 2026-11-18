"""Copied from tests/test_invoices.py in the repository."""

"""Invoices for full months (no proration)."""


def amounts(invoice):
    return (invoice.subtotal_cents, invoice.discount_cents, invoice.tax_cents, invoice.total_cents)


def test_hidden_plain_full_month(billing):
    billing.customer("c-a", "NL").subscription("s1", "c-a", "pro", seats=2)
    inv = billing.invoice("c-a", "2024-03")
    assert [(l.kind, l.description, l.amount_cents) for l in inv.lines] == [
        ("subscription", "Pro plan, 2 seats (2024-03-01 to 2024-03-31)", 9800)]
    assert amounts(inv) == (9800, 0, 2058, 11858)
    assert inv.number == "INV-2024-03-001"


def test_hidden_loyalty_without_coupon(billing):
    billing.customer("c-a", "DE", "gold").subscription("s1", "c-a", "business", seats=4)
    billing.calls("c-a", "2024-03-03", 203000)
    inv = billing.invoice("c-a", "2024-03")
    assert [(d.key, d.description, d.amount_cents) for d in inv.discounts] == [
        ("loyalty", "loyalty gold (10%)", 3969)]
    assert amounts(inv) == (39690, 3969, 6787, 42508)


def test_hidden_coupon_without_tier(billing):
    billing.customer("c-a", "FR").subscription("s1", "c-a", "pro", seats=3, coupon="WELCOME20")
    billing.calls("c-a", "2024-03-03", 52500)
    inv = billing.invoice("c-a", "2024-03")
    assert [(d.key, d.description, d.amount_cents) for d in inv.discounts] == [
        ("coupon", "coupon WELCOME20 (20%)", 2940)]
    assert inv.lines[1].description == "API calls over plan: 2,500 (3 x 1,000)"
    assert amounts(inv) == (14820, 2940, 2376, 14256)


def test_hidden_expired_coupon_is_ignored(billing):
    billing.customer("c-a", "GB", "silver").subscription("s1", "c-a", "pro", seats=2, coupon="OLD15")
    inv = billing.invoice("c-a", "2024-03")
    assert [d.key for d in inv.discounts] == ["loyalty"]
    assert inv.coupon_code == ""
    assert amounts(inv) == (9800, 490, 1862, 11172)


def test_hidden_one_off_charges_are_not_discounted(billing):
    billing.customer("c-a", "CH", "platinum").subscription("s1", "c-a", "starter", seats=1)
    billing.charge("c-a", "2024-03-09", "Training", 20000)
    inv = billing.invoice("c-a", "2024-03")
    assert inv.lines[-1].description == "Training (2024-03-09)"
    assert inv.discount("loyalty").amount_cents == 285
    assert inv.tax_label == "Tax CH 8.1%"
    assert amounts(inv) == (21900, 285, 1751, 23366)


def test_hidden_tax_exempt(billing):
    billing.customer("c-a", "FR", tax_exempt=True).subscription("s1", "c-a", "starter", seats=5, coupon="HALF")
    inv = billing.invoice("c-a", "2024-03")
    assert inv.tax_label == "Tax exempt"
    assert amounts(inv) == (9500, 4750, 0, 4750)


def test_hidden_small_balance_is_written_off(billing):
    billing.customer("c-a", "DE").subscription("s1", "c-a", "starter", seats=1, coupon="FLAT10",
                                               end="2024-01-31")
    billing.charge("c-a", "2024-02-02", "Late fee", 40)
    inv = billing.invoice("c-a", "2024-02")
    assert inv.written_off_cents == 40
    assert inv.total_cents == 0
    assert inv.notes == ["Small balance written off"]


def test_hidden_nothing_to_bill(billing):
    billing.customer("c-a").subscription("s1", "c-a", "pro", start="2024-05-01")
    assert billing.invoice("c-a", "2024-04") is None


def test_hidden_numbers_follow_customer_order(billing):
    billing.customer("c-b").customer("c-idle").customer("c-a")
    billing.subscription("s1", "c-a", "pro").subscription("s2", "c-b", "pro")
    assert billing.invoice("c-a", "2024-03").number == "INV-2024-03-002"
    assert billing.invoice("c-b", "2024-03").number == "INV-2024-03-001"
