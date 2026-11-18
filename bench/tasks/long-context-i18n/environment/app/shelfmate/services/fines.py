"""Late fees: a fixed amount per day late, capped per loan."""

from __future__ import annotations

import datetime as dt

from shelfmate.utils.config import Settings
from shelfmate.utils.dates import days_between


def days_late(due: dt.date, returned_on: dt.date) -> int:
    return max(0, days_between(due, returned_on))


def late_fee_cents(due: dt.date, returned_on: dt.date, settings: Settings) -> int:
    """The fee for returning a loan due on ``due`` on ``returned_on``."""
    return min(days_late(due, returned_on) * settings.fine_per_day_cents,
               settings.fine_cap_cents)
