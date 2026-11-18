"""Date helpers for billing months (``YYYY-MM``)."""

import calendar
import datetime as dt
import re

from .errors import ValidationError

_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


def parse_date(text):
    try:
        return dt.date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ValidationError(f"invalid date {text!r} (expected YYYY-MM-DD)") from None


def parse_month(text):
    """``"2024-02"`` -> ``(2024, 2)``."""
    match = _MONTH.match(text or "")
    if not match or not 1 <= int(match.group(2)) <= 12:
        raise ValidationError(f"invalid month {text!r} (expected YYYY-MM)")
    return int(match.group(1)), int(match.group(2))


def days_in_month(year, month):
    return calendar.monthrange(year, month)[1]


def month_bounds(year, month):
    """First and last day of the month."""
    return dt.date(year, month, 1), dt.date(year, month, days_in_month(year, month))


def month_label(year, month):
    return f"{year:04d}-{month:02d}"


def inclusive_days(start, end):
    """Days from ``start`` to ``end``, both included (0 if ``end`` is before ``start``)."""
    return max(0, (end - start).days + 1)


def previous_month(year, month):
    return (year - 1, 12) if month == 1 else (year, month - 1)
