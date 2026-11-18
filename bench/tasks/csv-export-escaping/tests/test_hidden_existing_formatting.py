from datetime import date
from decimal import Decimal

from reports.formatting import format_date, format_money, format_quantity


def test_hidden_format_money():
    assert format_money(Decimal("1234.5")) == "1234.50"
    assert format_money(Decimal("0")) == "0.00"
    assert format_money(Decimal("2.675")) == "2.68"
    assert format_money(Decimal("-12")) == "-12.00"


def test_hidden_format_quantity():
    assert format_quantity(Decimal("3")) == "3"
    assert format_quantity(Decimal("3.000")) == "3"
    assert format_quantity(Decimal("2.50")) == "2.5"


def test_hidden_format_date():
    assert format_date(date(2024, 3, 1)) == "2024-03-01"
    assert format_date(None) == ""
