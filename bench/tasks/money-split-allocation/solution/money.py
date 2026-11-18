"""Conversion between currency amounts and integer cents."""

from decimal import Decimal, InvalidOperation


def to_cents(amount) -> int:
    """Converts an amount in currency units ("12.34", 12, Decimal("12.34")) to cents."""
    if isinstance(amount, bool) or not isinstance(amount, (str, int, Decimal)):
        raise TypeError(f"unsupported amount type: {type(amount).__name__}")
    try:
        value = Decimal(amount)
    except InvalidOperation:
        raise ValueError(f"not an amount: {amount!r}") from None
    if not value.is_finite():
        raise ValueError(f"not an amount: {amount!r}")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValueError(f"more than two decimal places: {amount!r}")
    return int(cents)


def format_cents(cents: int) -> str:
    """1234 -> "12.34", -5 -> "-0.05", 0 -> "0.00"."""
    sign = "-" if cents < 0 else ""
    units, rest = divmod(abs(cents), 100)
    return f"{sign}{units}.{rest:02d}"
