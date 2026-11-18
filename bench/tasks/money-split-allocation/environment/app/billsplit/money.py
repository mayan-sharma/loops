"""Conversion between currency amounts and integer cents."""

from decimal import Decimal


def to_cents(amount) -> int:
    """Converts an amount in currency units ("12.34", 12, Decimal("12.34")) to cents."""
    if isinstance(amount, bool) or not isinstance(amount, (str, int, Decimal)):
        raise TypeError(f"unsupported amount type: {type(amount).__name__}")
    return int(float(amount) * 100)


def format_cents(cents: int) -> str:
    """1234 -> "12.34", -5 -> "-0.05", 0 -> "0.00"."""
    sign = "-" if cents < 0 else ""
    units, rest = divmod(abs(cents), 100)
    return f"{sign}{units}.{rest:02d}"
