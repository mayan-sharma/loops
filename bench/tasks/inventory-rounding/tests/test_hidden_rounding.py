from decimal import ROUND_HALF_UP, Decimal

import pytest

from inventory import (
    Invoice,
    Product,
    invoice_subtotal,
    invoice_total,
    line_total,
    lines_csv,
    render_invoice,
    round_money,
    tax_amount,
)


def two_places(value):
    return isinstance(value, Decimal) and value.as_tuple().exponent == -2


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0.005", "0.01"),
        ("0.125", "0.13"),
        ("2.675", "2.68"),
        ("2.665", "2.67"),
        ("1.004", "1.00"),
        ("10", "10.00"),
        (Decimal("5.025"), "5.03"),
        (1.005, "1.01"),
        (2.675, "2.68"),
    ],
)
def test_hidden_round_money_half_up(raw, expected):
    result = round_money(raw)
    assert result == Decimal(expected)
    assert two_places(result)


@pytest.mark.parametrize(
    "price, qty, disc, expected",
    [
        ("1.005", 1, "0", "1.01"),
        (1.005, 1, "0", "1.01"),
        ("0.125", 1, "0", "0.13"),
        ("0.335", 3, "0", "1.01"),
        ("10.05", 1, "50", "5.03"),
        ("2.35", 1, "10", "2.12"),
        ("19.99", 3, "15", "50.97"),
        ("0.333", 1, "0", "0.33"),
    ],
)
def test_hidden_line_total_half_up(price, qty, disc, expected):
    inv = Invoice("INV-1", "Acme")
    line = inv.add(Product("X-1", "Thing", price), qty, discount_pct=disc)
    result = line_total(line)
    assert result == Decimal(expected)
    assert two_places(result)


def test_hidden_subtotal_is_sum_of_rounded_lines():
    inv = Invoice("INV-2291", "Acme")
    tie = Product("CT-1", "Cable tie", "0.333")
    for _ in range(3):
        inv.add(tie, 1)
    assert [line_total(line) for line in inv.lines] == [Decimal("0.33")] * 3
    assert invoice_subtotal(inv) == Decimal("0.99")
    assert invoice_total(inv) == Decimal("0.99")
    assert two_places(invoice_subtotal(inv))
    assert two_places(invoice_total(inv))


def test_hidden_subtotal_half_cent_lines():
    inv = Invoice("INV-3", "Acme")
    clip = Product("CC-1", "Cable clip", "0.125")
    inv.add(clip, 1)
    inv.add(clip, 1)
    assert invoice_subtotal(inv) == Decimal("0.26")


def test_hidden_tax_on_rounded_subtotal():
    inv = Invoice("INV-4", "Acme", tax_rate_pct="50")
    tie = Product("CT-1", "Cable tie", "0.333")
    for _ in range(3):
        inv.add(tie, 1)
    assert invoice_subtotal(inv) == Decimal("0.99")
    assert tax_amount(inv) == Decimal("0.50")
    assert invoice_total(inv) == Decimal("1.49")
    assert two_places(tax_amount(inv))


def test_hidden_tax_half_up():
    inv = Invoice("INV-5", "Acme", tax_rate_pct="12.5")
    inv.add(Product("P-1", "Pen", "1.00"), 1)
    assert tax_amount(inv) == Decimal("0.13")
    assert invoice_total(inv) == Decimal("1.13")


def _expected(lines, rate):
    cent = Decimal("0.01")
    sub = Decimal("0.00")
    for price, qty, disc in lines:
        amount = Decimal(price) * qty * (100 - Decimal(disc)) / 100
        sub += amount.quantize(cent, rounding=ROUND_HALF_UP)
    tax = (sub * Decimal(rate) / 100).quantize(cent, rounding=ROUND_HALF_UP)
    return sub, tax, sub + tax


def test_hidden_large_invoice():
    lines = [
        ("19.99", 7, "12.5"),
        ("0.105", 13, "0"),
        ("3.335", 1, "0"),
        ("249.95", 2, "7.5"),
        ("0.015", 9, "33"),
        ("12.345", 4, "0"),
        ("5.55", 11, "2.5"),
    ]
    inv = Invoice("INV-9", "Big Customer", tax_rate_pct="8.25")
    for i, (price, qty, disc) in enumerate(lines):
        inv.add(Product(f"S-{i}", f"Item {i}", price), qty, discount_pct=disc)
    sub, tax, total = _expected(lines, "8.25")
    assert invoice_subtotal(inv) == sub
    assert tax_amount(inv) == tax
    assert invoice_total(inv) == total
    assert sum(line_total(line) for line in inv.lines) == invoice_subtotal(inv)


def test_hidden_report_lines_add_up():
    inv = Invoice("INV-2291", "Acme Ltd")
    tie = Product("CT-1", "Cable tie", "0.333")
    for _ in range(3):
        inv.add(tie, 1)
    inv.add(Product("SR-1", "Sticker roll", "1.005"), 1)
    rows = render_invoice(inv).splitlines()
    assert rows[-3].startswith("Subtotal:") and rows[-3].endswith("$2.00")
    assert rows[-1].startswith("Total:") and rows[-1].endswith("$2.00")
    item_rows = [r for r in rows if r.startswith(("CT-1", "SR-1"))]
    assert [r.split()[-1] for r in item_rows] == ["$0.33", "$0.33", "$0.33", "$1.01"]


def test_hidden_csv_uses_half_up():
    inv = Invoice("INV-6", "Acme")
    inv.add(Product("G-1", "Gizmo", "2.35"), 1, discount_pct="10")
    inv.add(Product("D-1", "Doohickey", "10.05"), 1, discount_pct="50")
    assert lines_csv(inv) == (
        "sku,name,quantity,unit_price,discount_pct,line_total\n"
        "G-1,Gizmo,1,2.35,10,2.12\n"
        "D-1,Doohickey,1,10.05,50,5.03\n"
    )
