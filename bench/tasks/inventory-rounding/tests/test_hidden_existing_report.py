from decimal import Decimal

from inventory import Invoice, Product, format_money, lines_csv, render_invoice


def test_hidden_format_money():
    assert format_money(Decimal("1234.5")) == "$1,234.50"
    assert format_money(Decimal("-3")) == "-$3.00"
    assert format_money(Decimal("7"), symbol="EUR ") == "EUR 7.00"


def test_hidden_render_invoice_rows():
    inv = Invoice("INV-7", "Acme Ltd", tax_rate_pct="10")
    inv.add(Product("W-1", "Widget", "10.00"), 2)
    text = render_invoice(inv)
    lines = text.splitlines()
    assert lines[0] == "Invoice INV-7"
    assert lines[1] == "Customer: Acme Ltd"
    assert lines[-3].startswith("Subtotal:") and lines[-3].endswith("$20.00")
    assert lines[-2].startswith("Tax (10%):") and lines[-2].endswith("$2.00")
    assert lines[-1].startswith("Total:") and lines[-1].endswith("$22.00")
    assert all(len(line) <= 64 for line in lines)


def test_hidden_lines_csv():
    inv = Invoice("INV-7", "Acme Ltd")
    inv.add(Product("W-1", "Widget", "10"), 2, discount_pct="12.5")
    assert lines_csv(inv) == (
        "sku,name,quantity,unit_price,discount_pct,line_total\n"
        "W-1,Widget,2,10.00,12.5,17.50\n"
    )
