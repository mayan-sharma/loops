"""Euro amounts. The library keeps money as integer cents and shows ``€1,234.50``."""

from __future__ import annotations

SYMBOL = "€"


def format_money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    whole, rest = divmod(abs(cents), 100)
    return f"{sign}{SYMBOL}{whole:,}.{rest:02d}"
