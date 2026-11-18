"""Time handling: one place to get "now" so tests can pin it."""

from __future__ import annotations

import datetime as dt
import os

TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def parse_timestamp(text: str) -> dt.datetime:
    """Parse ``2024-05-01T09:30:00Z`` into a naive UTC datetime."""
    return dt.datetime.strptime(text, TIMESTAMP_FORMAT)


def format_timestamp(moment: dt.datetime) -> str:
    return moment.strftime(TIMESTAMP_FORMAT)


class Clock:
    """Wall-clock time in UTC (naive datetimes, whole seconds)."""

    def now(self) -> dt.datetime:
        return dt.datetime.now(dt.UTC).replace(tzinfo=None, microsecond=0)


class FixedClock(Clock):
    """A clock that always returns the same moment (for tests and replays)."""

    def __init__(self, moment: dt.datetime) -> None:
        self.moment = moment

    def now(self) -> dt.datetime:
        return self.moment

    def advance(self, **delta: float) -> None:
        self.moment += dt.timedelta(**delta)


def clock_from_env(environ: dict[str, str] | None = None) -> Clock:
    """``DESKQ_NOW=2024-05-01T09:30:00Z`` pins the time; otherwise the real clock."""
    value = (environ if environ is not None else os.environ).get("DESKQ_NOW")
    return FixedClock(parse_timestamp(value)) if value else Clock()
