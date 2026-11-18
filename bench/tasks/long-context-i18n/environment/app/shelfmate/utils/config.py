"""Where the data lives, what day it is, and the library's house rules."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from shelfmate.utils.dates import parse_date

DATA_DIR_ENV = "SHELFMATE_DATA_DIR"
TODAY_ENV = "SHELFMATE_TODAY"
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Settings:
    """House rules of the library. Money is in euro cents."""

    loan_days: int = 14
    max_loan_days: int = 60
    max_active_loans: int = 3
    max_renewals: int = 2
    fine_per_day_cents: int = 25
    fine_cap_cents: int = 500


def resolve_data_dir(arg: str | None, environ: Mapping[str, str]) -> Path:
    """``--data-dir`` wins over ``$SHELFMATE_DATA_DIR``, which wins over the default."""
    if arg:
        return Path(arg)
    if environ.get(DATA_DIR_ENV):
        return Path(environ[DATA_DIR_ENV])
    return DEFAULT_DATA_DIR


def resolve_today(arg: str | None, environ: Mapping[str, str]) -> dt.date:
    """``--today`` wins over ``$SHELFMATE_TODAY``, which wins over the system date."""
    if arg:
        return parse_date(arg)
    if environ.get(TODAY_ENV):
        return parse_date(environ[TODAY_ENV])
    return dt.date.today()
