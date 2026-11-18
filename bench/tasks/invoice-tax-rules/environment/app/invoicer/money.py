"""Money is always an int number of cents; these helpers convert to and from text."""

from __future__ import annotations

import re

_AMOUNT = re.compile(r"^(-)?(\d+)(?:\.(\d{1,2}))?$")


def parse_amount(text: str) -> int:
    """``"12.5"`` -> 1250, ``"-3"`` -> -300. At most two decimals; no thousands separators."""
    m = _AMOUNT.match(text.strip())
    if not m:
        raise ValueError(f"not an amount: {text!r}")
    sign, units, frac = m.groups()
    cents = int(units) * 100 + int((frac or "0").ljust(2, "0"))
    return -cents if sign else cents


def format_cents(cents: int) -> str:
    """1234567 -> ``"12,345.67"``, -5 -> ``"-0.05"``."""
    sign = "-" if cents < 0 else ""
    units, rem = divmod(abs(cents), 100)
    return f"{sign}{units:,}.{rem:02d}"
