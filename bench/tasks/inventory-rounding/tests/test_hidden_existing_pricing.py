from decimal import Decimal

from inventory import Invoice, Product, invoice_subtotal, invoice_total, line_total, tax_amount


def make_invoice(tax="0"):
    return Invoice("INV-1", "Acme", tax_rate_pct=tax)


def test_hidden_simple_line():
    inv = make_invoice()
    line = inv.add(Product("W-1", "Widget", "19.99"), 3)
    assert line_total(line) == Decimal("59.97")


def test_hidden_discounted_line():
    inv = make_invoice()
    line = inv.add(Product("W-1", "Widget", "20.00"), 2, discount_pct="25")
    assert line_total(line) == Decimal("30.00")


def test_hidden_subtotal_tax_total():
    inv = make_invoice(tax="10")
    inv.add(Product("W-1", "Widget", "10.00"), 2)
    inv.add(Product("G-1", "Gadget", "5.50"), 1)
    assert invoice_subtotal(inv) == Decimal("25.50")
    assert tax_amount(inv) == Decimal("2.55")
    assert invoice_total(inv) == Decimal("28.05")


def test_hidden_empty_invoice():
    inv = make_invoice(tax="8")
    assert invoice_subtotal(inv) == Decimal("0.00")
    assert invoice_total(inv) == Decimal("0.00")
