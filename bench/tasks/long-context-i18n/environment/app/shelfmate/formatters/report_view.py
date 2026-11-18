"""The ``stats`` summary."""

from __future__ import annotations

from shelfmate.formatters.money import format_money
from shelfmate.services import LibraryStats


def render_stats(stats: LibraryStats) -> str:
    return "\n".join([
        f"Books: {stats.books} ({stats.copies} copies)",
        f"Members: {stats.members}",
        f"Active loans: {stats.active_loans} ({stats.overdue_loans} overdue)",
        f"Fines collected: {format_money(stats.fines_cents)}",
    ])
