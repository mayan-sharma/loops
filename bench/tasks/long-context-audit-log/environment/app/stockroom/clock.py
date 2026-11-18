"""Time for stockroom.

Everything that needs "now" asks the context's clock instead of calling
``datetime.now()`` itself, so tests (and replays) can pin the time. All timestamps are
UTC and stored as text like ``2024-05-01T09:30:00Z``.

``$STOCKROOM_NOW`` (same format; an explicit offset such as ``+02:00`` is converted to
UTC) pins the CLI's clock to a fixed moment.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Protocol

from stockroom.errors import ValidationError

UTC = dt.timezone.utc
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NOW_ENV = "STOCKROOM_NOW"


class Clock(Protocol):
    def now(self) -> dt.datetime:  # pragma: no cover - protocol
        """The current moment, timezone-aware, in UTC, whole seconds."""


class SystemClock:
    """The real clock."""

    def now(self) -> dt.datetime:
        return dt.datetime.now(UTC).replace(microsecond=0)


class FixedClock:
    """A clock that always returns the same moment (tests, ``$STOCKROOM_NOW``)."""

    def __init__(self, moment: dt.datetime) -> None:
        self._moment = to_utc(moment)

    def now(self) -> dt.datetime:
        return self._moment

    def __repr__(self) -> str:
        return f"FixedClock({format_timestamp(self._moment)})"


def to_utc(moment: dt.datetime) -> dt.datetime:
    """Aware UTC datetime, whole seconds; a naive datetime is taken to be UTC already."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).replace(microsecond=0)


def parse_timestamp(text: str) -> dt.datetime:
    try:
        moment = dt.datetime.fromisoformat(text.strip())
    except ValueError:
        raise ValidationError(
            f"invalid timestamp {text!r} (expected e.g. 2024-05-01T09:30:00Z)"
        ) from None
    return to_utc(moment)


def format_timestamp(moment: dt.datetime) -> str:
    return to_utc(moment).strftime(TIMESTAMP_FORMAT)


def clock_from_env(environ: dict[str, str] | None = None) -> Clock:
    environ = os.environ if environ is None else environ
    pinned = environ.get(NOW_ENV)
    if pinned:
        return FixedClock(parse_timestamp(pinned))
    return SystemClock()
