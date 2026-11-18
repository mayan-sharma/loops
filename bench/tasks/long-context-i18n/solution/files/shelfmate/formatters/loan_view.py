"""The ``loans`` and ``overdue`` listings."""

from __future__ import annotations

import datetime as dt
from typing import Sequence

from shelfmate.formatters.table import render_table
from shelfmate.i18n import ENGLISH, Translator
from shelfmate.services import LoanEntry
from shelfmate.utils.dates import format_date
from shelfmate.utils.text import truncate

TITLE_WIDTH = 30
NAME_WIDTH = 20


def _title_and_member(entry: LoanEntry) -> list[str]:
    return [truncate(entry.book.title, TITLE_WIDTH), truncate(entry.member.name, NAME_WIDTH)]


def render_loans(entries: Sequence[LoanEntry], t: Translator = ENGLISH) -> str:
    """Active loans, then a blank line and how many there are."""
    if not entries:
        return t("loans.empty")
    headers = [t("column.title"), t("column.member"), t("column.due")]
    rows = [[*_title_and_member(e), format_date(e.loan.due)] for e in entries]
    lines = render_table(headers, rows)
    lines += ["", t.plural("loans.count", len(entries))]
    return "\n".join(lines)


def render_overdue(entries: Sequence[LoanEntry], today: dt.date,
                   t: Translator = ENGLISH) -> str:
    if not entries:
        return t("overdue.empty")
    headers = [t("column.title"), t("column.member"), t("column.due"),
               t("column.days_overdue")]
    rows = [
        [*_title_and_member(e), format_date(e.loan.due), str(e.loan.days_overdue(today))]
        for e in entries
    ]
    return "\n".join(render_table(headers, rows, align="lllr"))
