"""The data behind the `report` command.

A Report is built by :mod:`spendwise.services.report_service` and rendered by
:mod:`spendwise.formatters.text_report`. All amounts are integer USD cents.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

GROUPINGS = ("category", "month", "merchant")


@dataclass(frozen=True)
class ReportRow:
    label: str
    count: int
    amount_cents: int
    share: float  # percentage of the report total, e.g. 42.5

    @property
    def average_cents(self) -> int:
        return round(self.amount_cents / self.count) if self.count else 0


@dataclass(frozen=True)
class Report:
    start: dt.date
    end: dt.date
    group_by: str
    rows: list[ReportRow] = field(default_factory=list)
    total_count: int = 0
    total_cents: int = 0
    refunds_cents: int = 0  # sum of the negative amounts included in the total

    def __post_init__(self) -> None:
        if self.group_by not in GROUPINGS:
            raise ValueError(f"unknown grouping {self.group_by!r}")

    @property
    def is_empty(self) -> bool:
        return self.total_count == 0

    @property
    def gross_cents(self) -> int:
        """Total before refunds."""
        return self.total_cents - self.refunds_cents

    def row(self, label: str) -> ReportRow | None:
        for row in self.rows:
            if row.label == label:
                return row
        return None
