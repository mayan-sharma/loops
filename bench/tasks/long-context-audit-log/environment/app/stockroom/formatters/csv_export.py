"""CSV exports for the accounting spreadsheet."""

from __future__ import annotations

import csv
import io

from stockroom.models import Item, StockLevel

STOCK_HEADER = ["sku", "name", "location", "quantity", "unit_cost", "value"]


def stock_csv(levels: list[StockLevel], items: dict[str, Item]) -> str:
    """One line per stock level, with the value at unit cost (2 decimals)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(STOCK_HEADER)
    for level in levels:
        item = items.get(level.sku)
        name = item.name if item else ""
        cost = item.unit_cost if item else 0.0
        writer.writerow([level.sku, name, level.location, level.quantity, f"{cost:.2f}",
                         f"{round(cost * level.quantity, 2):.2f}"])
    return buffer.getvalue()
