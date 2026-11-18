"""The ``stats`` summary."""

from __future__ import annotations

from shelfmate.formatters.money import format_money
from shelfmate.i18n import ENGLISH, Translator
from shelfmate.services import LibraryStats


def render_stats(stats: LibraryStats, t: Translator = ENGLISH) -> str:
    return "\n".join([
        t("stats.books", books=stats.books, copies=stats.copies),
        t("stats.members", members=stats.members),
        t("stats.loans", active=stats.active_loans, overdue=stats.overdue_loans),
        t("stats.fines", fines=format_money(stats.fines_cents)),
    ])
