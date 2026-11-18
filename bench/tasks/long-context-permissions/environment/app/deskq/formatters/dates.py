"""Human-friendly dates and ages."""

from __future__ import annotations

import datetime as dt


def short_date(moment: dt.datetime) -> str:
    return moment.strftime("%Y-%m-%d")


def short_datetime(moment: dt.datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M")


def age(moment: dt.datetime, now: dt.datetime) -> str:
    """Compact age: ``45m``, ``5h``, ``3d``, ``6w``."""
    seconds = max(0, int((now - moment).total_seconds()))
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    days = seconds // 86400
    if days < 28:
        return f"{days}d"
    return f"{days // 7}w"
