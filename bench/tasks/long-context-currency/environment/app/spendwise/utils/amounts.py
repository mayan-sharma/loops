"""Parsing user-entered amounts into integer cents."""

from __future__ import annotations

import re

from spendwise.utils.errors import ValidationError

_AMOUNT = re.compile(r"^(-)?\$?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$")


def parse_amount(text: str) -> int:
    """``"12.5"`` -> 1250, ``"$1,234.56"`` -> 123456, ``"-5"`` -> -500 (a refund)."""
    value = (text or "").strip().replace(" ", "")
    match = _AMOUNT.match(value)
    if not match:
        raise ValidationError(f"invalid amount '{text}': expected e.g. 12.50")
    negative, whole, frac = match.groups()
    cents = int(whole.replace(",", "")) * 100 + int((frac or "0").ljust(2, "0"))
    if cents == 0:
        raise ValidationError("amount must not be zero")
    return -cents if negative else cents


def cents_to_decimal_str(cents: int) -> str:
    """1234 -> "12.34", -5 -> "-0.05" (no symbol, no thousands separators)."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"
