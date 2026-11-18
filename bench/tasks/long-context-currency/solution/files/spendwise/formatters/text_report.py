"""Plain-text rendering of a :class:`~spendwise.models.report.Report`."""

from __future__ import annotations

from spendwise.formatters.money import format_money, format_percent
from spendwise.formatters.table import Column, render_table
from spendwise.models.report import Report
from spendwise.repositories.rate_repository import USD, Currency
from spendwise.utils.dates import format_range

LABEL_HEADERS = {"category": "Category", "month": "Month", "merchant": "Merchant"}
LABEL_WIDTH = 18


def report_columns(group_by: str) -> list[Column]:
    return [
        Column(LABEL_HEADERS[group_by], LABEL_WIDTH),
        Column("Count", 5, "right"),
        Column("Amount", 12, "right"),
        Column("Share", 6, "right"),
    ]


def report_header(report: Report, currency: Currency = USD) -> list[str]:
    return [
        f"Expense report: {format_range(report.start, report.end)}",
        f"Grouped by: {report.group_by}",
        f"Currency: {currency.code}",
    ]


def money_formatter(currency: Currency):
    """A function formatting USD cents as an amount in ``currency``."""
    return lambda usd_cents: format_money(currency.convert(usd_cents), currency.symbol)


def render_report(report: Report, currency: Currency = USD) -> str:
    """The full report as text, ending with a newline. Amounts are shown in ``currency``."""
    format_money = money_formatter(currency)
    rows = [
        [row.label, str(row.count), format_money(row.amount_cents), format_percent(row.share)]
        for row in report.rows
    ]
    footer = ["Total", str(report.total_count), format_money(report.total_cents), "100.0%"]
    lines = report_header(report, currency) + [""]
    lines += render_table(report_columns(report.group_by), rows, footer, truncate_first=True)
    if report.refunds_cents:
        lines.append("")
        lines.append(f"Refunds included in the total: {format_money(report.refunds_cents)}")
    return "\n".join(lines) + "\n"
