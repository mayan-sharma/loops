"""Cron expressions: parsing and matching."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .errors import CronSyntaxError
from .fields import DAY_OF_MONTH, DAY_OF_WEEK, HOUR, MINUTE, MONTH, parse_field

MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


def cron_weekday(day: dt.date) -> int:
    """Day of the week in cron numbering: Sunday = 0 ... Saturday = 6."""
    return (day.weekday() + 1) % 7


@dataclass(frozen=True)
class CronExpression:
    """A parsed five-field cron expression.

    Each field is stored as the set of values it allows. ``dom_restricted`` and
    ``dow_restricted`` record whether the day-of-month / day-of-week field was
    anything other than a bare ``*``.
    """

    text: str
    minutes: frozenset[int]
    hours: frozenset[int]
    days_of_month: frozenset[int]
    months: frozenset[int]
    days_of_week: frozenset[int]
    dom_restricted: bool
    dow_restricted: bool

    @classmethod
    def parse(cls, text: str) -> CronExpression:
        source = text.strip()
        expanded = MACROS.get(source.lower(), source)
        if expanded.startswith("@"):
            raise CronSyntaxError(f"unknown macro {source!r}")
        parts = expanded.split()
        if len(parts) != 5:
            raise CronSyntaxError(f"expected 5 fields, got {len(parts)}: {text!r}")
        minute, hour, dom, month, dow = parts
        return cls(
            text=source,
            minutes=parse_field(minute, MINUTE),
            hours=parse_field(hour, HOUR),
            days_of_month=parse_field(dom, DAY_OF_MONTH),
            months=parse_field(month, MONTH),
            days_of_week=parse_field(dow, DAY_OF_WEEK),
            dom_restricted=dom != "*",
            dow_restricted=dow != "*",
        )

    def matches_day(self, day: dt.date) -> bool:
        """Whether jobs with this expression run at all on ``day``."""
        if day.month not in self.months:
            return False
        dom_ok = day.day in self.days_of_month
        dow_ok = cron_weekday(day) in self.days_of_week
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        return dom_ok and dow_ok

    def matches(self, moment: dt.datetime) -> bool:
        """Whether this expression fires at ``moment`` (seconds are ignored)."""
        return (
            self.matches_day(moment.date())
            and moment.hour in self.hours
            and moment.minute in self.minutes
        )

    def __str__(self) -> str:
        return self.text


def parse(text: str) -> CronExpression:
    """Parse ``text`` into a :class:`CronExpression` (raises CronSyntaxError)."""
    return CronExpression.parse(text)
