from decimal import Decimal

import pytest

from inventory import Invoice, LineItem, Product, to_decimal


def test_hidden_to_decimal_goes_through_str_for_floats():
    assert to_decimal(19.99) == Decimal("19.99")
    assert to_decimal("  4.50 ") == Decimal("4.50")
    assert to_decimal(3) == Decimal("3")


def test_hidden_to_decimal_rejects_garbage():
    with pytest.raises(ValueError):
        to_decimal("abc")
    with pytest.raises(TypeError):
        to_decimal(True)


def test_hidden_product_price_is_decimal():
    p = Product("A-1", "Apple", 0.5)
    assert p.unit_price == Decimal("0.5")


def test_hidden_negative_price_rejected():
    with pytest.raises(ValueError):
        Product("A-1", "Apple", "-1")


def test_hidden_line_validation():
    p = Product("A-1", "Apple", "1")
    with pytest.raises(ValueError):
        LineItem(p, 0)
    with pytest.raises(ValueError):
        LineItem(p, 1, Decimal("101"))
    with pytest.raises(TypeError):
        LineItem(p, 1.5)


def test_hidden_invoice_add_and_remove():
    inv = Invoice("INV-1", "Bob")
    p = Product("A-1", "Apple", "1")
    q = Product("B-2", "Banana", "2")
    inv.add(p, 1)
    inv.add(q, 2)
    inv.add(p, 3)
    assert inv.remove_sku("A-1") == 2
    assert [line.product.sku for line in inv.lines] == ["B-2"]
