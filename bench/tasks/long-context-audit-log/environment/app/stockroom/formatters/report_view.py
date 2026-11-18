"""Reports for display."""

from __future__ import annotations

from stockroom.formatters.money import format_money
from stockroom.formatters.table import Column, render_table
from stockroom.services.report_service import ItemTotal, LowStockLine, ValuationLine

LOW_STOCK_COLUMNS = [
    Column("SKU", 12),
    Column("Name", 28),
    Column("On hand", 7, "right"),
    Column("Reorder", 7, "right"),
    Column("Short", 5, "right"),
]
VALUATION_COLUMNS = [Column("Location", 10), Column("Units", 8, "right"), Column("Value", 12, "right")]
TOTALS_COLUMNS = [Column("SKU", 12), Column("Name", 28), Column("On hand", 7, "right"),
                  Column("Locations", 9, "right")]


def low_stock_report(lines: list[LowStockLine]) -> list[str]:
    if not lines:
        return ["nothing is low on stock"]
    rows = [[l.item.sku, l.item.name, l.on_hand, l.item.reorder_level, l.shortfall] for l in lines]
    return render_table(LOW_STOCK_COLUMNS, rows)


def valuation_report(lines: list[ValuationLine], total: float, symbol: str = "$") -> list[str]:
    rows = [[l.location, l.units, format_money(l.value, symbol)] for l in lines]
    units = sum(l.units for l in lines)
    return render_table(VALUATION_COLUMNS, rows, footer=["Total", units, format_money(total, symbol)])


def totals_report(totals: list[ItemTotal]) -> list[str]:
    if not totals:
        return ["no items"]
    rows = [[t.item.sku, t.item.name, t.on_hand, t.locations] for t in totals]
    return render_table(TOTALS_COLUMNS, rows)
