"""Date parsing and month arithmetic.

spendwise only accepts ISO dates (``YYYY-MM-DD``) and months (``YYYY-MM``) on the
command line and in its data files.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re

from spendwise.utils.errors import ValidationError

_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


def parse_date(text: str) -> dt.date:
    """Parse an ISO date, raising ValidationError with a readable message."""
    value = (text or "").strip()
    try:
        if len(value) != 10:
            raise ValueError(value)
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"invalid date '{text}': expected YYYY-MM-DD") from None


def parse_optional_date(text: str | None) -> dt.date | None:
    return None if text in (None, "") else parse_date(text)


def parse_month(text: str) -> tuple[dt.date, dt.date]:
    """``"2024-03"`` -> (2024-03-01, 2024-03-31)."""
    match = _MONTH.match((text or "").strip())
    if not match:
        raise ValidationError(f"invalid month '{text}': expected YYYY-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValidationError(f"invalid month '{text}': expected YYYY-MM")
    return month_bounds(year, month)


def month_bounds(year: int, month: int) -> tuple[dt.date, dt.date]:
    last_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, 1), dt.date(year, month, last_day)


def month_key(day: dt.date) -> str:
    """The ``YYYY-MM`` label of the month containing ``day``."""
    return f"{day.year:04d}-{day.month:02d}"


def current_month(today: dt.date | None = None) -> str:
    return month_key(today or dt.date.today())


def iter_months(start: dt.date, end: dt.date):
    """Yield ``YYYY-MM`` keys from start's month through end's month, inclusive."""
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield f"{year:04d}-{month:02d}"
        month += 1
        if month == 13:
            year, month = year + 1, 1


def format_range(start: dt.date, end: dt.date) -> str:
    return f"{start.isoformat()} to {end.isoformat()}"
