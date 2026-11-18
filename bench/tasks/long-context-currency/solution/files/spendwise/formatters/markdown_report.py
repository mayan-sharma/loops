"""Markdown rendering of a Report, for pasting into notes and wikis."""

from __future__ import annotations

from spendwise.formatters.money import format_percent
from spendwise.formatters.text_report import LABEL_HEADERS, money_formatter
from spendwise.models.report import Report
from spendwise.repositories.rate_repository import USD, Currency
from spendwise.utils.dates import format_range


def _escape(text: str) -> str:
    return text.replace("|", "\\|")


def render_report_markdown(report: Report, currency: Currency = USD) -> str:
    """The report as a Markdown section with a table, ending with a newline."""
    format_money = money_formatter(currency)
    lines = [
        f"## Expense report: {format_range(report.start, report.end)}",
        "",
        f"Grouped by {report.group_by}, amounts in {currency.code}.",
        "",
        f"| {LABEL_HEADERS[report.group_by]} | Count | Amount | Share |",
        "|---|---:|---:|---:|",
    ]
    for row in report.rows:
        lines.append(
            f"| {_escape(row.label)} | {row.count} | {format_money(row.amount_cents)} "
            f"| {format_percent(row.share)} |"
        )
    lines.append(
        f"| **Total** | **{report.total_count}** | **{format_money(report.total_cents)}** "
        f"| **100.0%** |"
    )
    if report.refunds_cents:
        lines += ["", f"_Refunds included in the total: {format_money(report.refunds_cents)}_"]
    return "\n".join(lines) + "\n"
