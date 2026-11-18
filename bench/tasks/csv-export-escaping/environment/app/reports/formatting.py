"""How numbers and dates appear in the exports.

Finance imports these files into their ledger, which expects plain numbers: no currency
symbol, no thousands separator, a dot as the decimal point.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def format_money(amount: Decimal) -> str:
    """``Decimal("1234.5")`` -> ``"1234.50"``; rounds half up to cents."""
    return str(Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP))


def format_quantity(quantity: Decimal) -> str:
    """Whole quantities without decimals (``"3"``), fractional ones as given (``"2.5"``)."""
    quantity = Decimal(quantity)
    if quantity == quantity.to_integral_value():
        return str(quantity.quantize(Decimal(1)))
    return format(quantity.normalize(), "f")


def format_date(value: date | None) -> str:
    """ISO 8601 (``"2024-03-01"``), or an empty string for no date."""
    return value.isoformat() if value is not None else ""
