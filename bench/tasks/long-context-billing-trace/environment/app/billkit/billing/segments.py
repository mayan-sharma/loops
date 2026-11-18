"""Splits a subscription's billing month into service segments.

A segment is a run of consecutive days on which the subscription is active with the same
plan and seat count. A plan change dated D takes effect on D: the old plan covers the
days before D, the new plan D onwards.
"""

import datetime as dt
from dataclasses import dataclass

from ..dates import inclusive_days, month_bounds


@dataclass(frozen=True)
class Segment:
    plan: str
    seats: int
    first: dt.date
    last: dt.date

    @property
    def days(self):
        return inclusive_days(self.first, self.last)


def service_segments(subscription, year, month):
    """Segments of ``subscription`` within the month, in date order (may be empty)."""
    month_first, month_last = month_bounds(year, month)
    first = max(month_first, subscription.start)
    last = month_last if subscription.end is None else min(month_last, subscription.end)
    if last < first:
        return []

    boundaries = sorted({c.date for c in subscription.changes if first < c.date <= last})
    segments = []
    start = first
    for boundary in boundaries + [last + dt.timedelta(days=1)]:
        end = boundary - dt.timedelta(days=1)
        plan, seats = subscription.state_on(start)
        segments.append(Segment(plan, seats, start, end))
        start = boundary
    return _merge_identical(segments)


def _merge_identical(segments):
    """Join neighbouring segments whose plan and seats did not actually change."""
    merged = []
    for seg in segments:
        if merged and merged[-1].plan == seg.plan and merged[-1].seats == seg.seats:
            merged[-1] = Segment(seg.plan, seg.seats, merged[-1].first, seg.last)
        else:
            merged.append(seg)
    return merged


def covers_whole_month(segment, year, month):
    month_first, month_last = month_bounds(year, month)
    return segment.first == month_first and segment.last == month_last
