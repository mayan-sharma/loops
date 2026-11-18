import pytest

from invoicer import Invoice, LineItem, invoice_from_dict


def test_hidden_line_net_and_subtotal():
    inv = Invoice("INV-1", "DE", [LineItem("a", 3, 199), LineItem("b", 1, 1000)])
    assert inv.lines[0].net == 597
    assert inv.subtotal == 1597


def test_hidden_discount_line_reduces_subtotal():
    inv = Invoice("INV-1", "DE", [LineItem("a", 1, 1000), LineItem("Discount", 1, -150)])
    assert inv.subtotal == 850


def test_hidden_default_category():
    assert LineItem("a", 1, 100).category == "general"


def test_hidden_invoice_from_dict():
    inv = invoice_from_dict({"number": "INV-9", "region": "FR", "lines": [
        {"description": "Widget", "quantity": 2, "unit_price": "12.50"},
        {"description": "Cookbook", "unit_price": 18, "category": "books"},
    ]})
    assert inv.number == "INV-9" and inv.region == "FR"
    assert inv.lines == [LineItem("Widget", 2, 1250), LineItem("Cookbook", 1, 1800, "books")]


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True])
def test_hidden_invoice_from_dict_bad_quantity(quantity):
    with pytest.raises(ValueError):
        invoice_from_dict({"number": "X", "region": "DE", "lines": [
            {"description": "a", "quantity": quantity, "unit_price": "1"}]})
