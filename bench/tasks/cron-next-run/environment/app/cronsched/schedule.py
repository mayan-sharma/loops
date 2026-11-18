"""Computing when a cron expression fires next."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator

from .errors import ScheduleError
from .expression import CronExpression

# How far ahead next_run() looks before giving up (covers the gaps between Feb 29ths).
SEARCH_YEARS = 10


def _as_expression(expr: str | CronExpression) -> CronExpression:
    return expr if isinstance(expr, CronExpression) else CronExpression.parse(expr)


def next_run(expr: str | CronExpression, after: dt.datetime) -> dt.datetime:
    """The first time strictly after ``after`` at which ``expr`` fires.

    Run times are whole minutes (seconds and microseconds are zero). ``after`` may
    have seconds; the result keeps its tzinfo. Raises ScheduleError if nothing
    matches within SEARCH_YEARS years.
    """
    cron = _as_expression(expr)
    start = after.replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
    hours = sorted(cron.hours)
    minutes = sorted(cron.minutes)
    day = start.date()
    for _ in range(SEARCH_YEARS * 366 + 1):
        if cron.matches_day(day):
            for hour in hours:
                for minute in minutes:
                    candidate = start.replace(
                        year=day.year, month=day.month, day=day.day, hour=hour, minute=minute
                    )
                    if candidate >= start:
                        return candidate
        day += dt.timedelta(days=1)
    raise ScheduleError(f"{cron.text!r} does not fire in the next {SEARCH_YEARS} years")


def iter_runs(expr: str | CronExpression, after: dt.datetime) -> Iterator[dt.datetime]:
    """All run times after ``after``, in order (an endless iterator)."""
    cron = _as_expression(expr)
    current = after
    while True:
        current = next_run(cron, current)
        yield current


def next_runs(expr: str | CronExpression, after: dt.datetime, count: int) -> list[dt.datetime]:
    """The next ``count`` run times after ``after``."""
    if count < 0:
        raise ValueError("count must not be negative")
    runs = iter_runs(expr, after)
    return [next(runs) for _ in range(count)]
