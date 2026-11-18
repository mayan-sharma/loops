"""Money for display: ``$1,234.50``, ``-$3.10``."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def format_money(amount: float, symbol: str = "$") -> str:
    value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol}{abs(value):,.2f}"


def format_unit_cost(amount: float, symbol: str = "$") -> str:
    return format_money(amount, symbol)
