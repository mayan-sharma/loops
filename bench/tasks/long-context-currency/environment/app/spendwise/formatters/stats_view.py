"""The `stats` command's output."""

from __future__ import annotations

from spendwise.formatters.money import format_count, format_money
from spendwise.services.stats_service import Stats


def render_stats(stats: Stats, category_names: dict[str, str]) -> str:
    largest = stats.largest
    category = category_names.get(largest.category, largest.category)
    lines = [
        f"Period:            {stats.first_day.isoformat()} to {stats.last_day.isoformat()} "
        f"({format_count(stats.days, 'day')})",
        f"Expenses:          {stats.count}"
        + (f" (including {format_count(stats.refund_count, 'refund')})" if stats.refund_count else ""),
        f"Total:             {format_money(stats.total_cents)}",
        f"Average expense:   {format_money(stats.average_cents)}",
        f"Per day:           {format_money(stats.per_day_cents)}",
        f"Largest:           {format_money(largest.amount_cents)} at {largest.merchant} "
        f"on {largest.date.isoformat()} ({category})",
        f"Most visited:      {stats.busiest_merchant} "
        f"({format_count(stats.busiest_merchant_visits, 'visit')})",
        f"Busiest weekday:   {stats.busiest_weekday}",
    ]
    return "\n".join(lines) + "\n"
