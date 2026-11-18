"""Stock levels and locations for display."""

from __future__ import annotations

from stockroom.formatters.table import Column, render_table
from stockroom.models import Location, StockLevel

STOCK_COLUMNS = [Column("SKU", 12), Column("Location", 10), Column("Quantity", 8, "right")]
LOCATION_COLUMNS = [
    Column("Code", 8),
    Column("Name", 28),
    Column("Kind", 6),
    Column("Capacity", 8, "right"),
    Column("Used", 8, "right"),
]


def stock_table(levels: list[StockLevel]) -> list[str]:
    if not levels:
        return ["no stock"]
    rows = [[l.sku, l.location, l.quantity] for l in levels]
    total = sum(l.quantity for l in levels)
    return render_table(STOCK_COLUMNS, rows, footer=["Total", "", total])


def location_table(locations: list[Location], used: dict[str, int]) -> list[str]:
    if not locations:
        return ["no locations"]
    rows = [[l.code, l.name, l.kind, "-" if l.capacity is None else l.capacity,
             used.get(l.code, 0)] for l in locations]
    return render_table(LOCATION_COLUMNS, rows)
