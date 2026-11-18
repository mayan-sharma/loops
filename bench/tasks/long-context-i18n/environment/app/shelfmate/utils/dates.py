"""Date parsing and arithmetic. Dates are always shown as ISO ``YYYY-MM-DD``."""

from __future__ import annotations

import datetime as dt

from shelfmate.errors import ValidationError


def parse_date(text: str) -> dt.date:
    """Parse ``YYYY-MM-DD``; anything else is a :class:`ValidationError`."""
    try:
        return dt.date.fromisoformat(text.strip())
    except (AttributeError, ValueError):
        raise ValidationError(f"invalid date '{text}' (expected YYYY-MM-DD)") from None


def format_date(value: dt.date) -> str:
    return value.isoformat()


def add_days(value: dt.date, days: int) -> dt.date:
    return value + dt.timedelta(days=days)


def days_between(start: dt.date, end: dt.date) -> int:
    """Whole days from ``start`` to ``end`` (negative if ``end`` is earlier)."""
    return (end - start).days


def parse_optional_date(text: str | None) -> dt.date | None:
    if text is None or text == "":
        return None
    return parse_date(text)
