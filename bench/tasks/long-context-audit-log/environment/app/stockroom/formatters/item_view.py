"""Items for display."""

from __future__ import annotations

from stockroom.formatters.money import format_unit_cost
from stockroom.formatters.table import Column, render_table
from stockroom.models import Item, StockLevel

ITEM_COLUMNS = [
    Column("SKU", 12),
    Column("Name", 28),
    Column("Category", 12),
    Column("Unit", 4),
    Column("Cost", 9, "right"),
    Column("Reorder", 7, "right"),
]


def item_table(items: list[Item], symbol: str = "$") -> list[str]:
    if not items:
        return ["no items"]
    rows = [[i.sku, i.name, i.category or "-", i.unit, format_unit_cost(i.unit_cost, symbol),
             i.reorder_level] for i in items]
    return render_table(ITEM_COLUMNS, rows)


def item_details(item: Item, levels: list[StockLevel], symbol: str = "$") -> list[str]:
    lines = [
        f"SKU:           {item.sku}",
        f"Name:          {item.name}",
        f"Category:      {item.category or '-'}",
        f"Unit:          {item.unit}",
        f"Unit cost:     {format_unit_cost(item.unit_cost, symbol)}",
        f"Reorder level: {item.reorder_level}",
        f"Created:       {item.created_at}",
        f"Updated:       {item.updated_at}",
    ]
    total = sum(level.quantity for level in levels)
    lines.append(f"On hand:       {total}")
    for level in levels:
        lines.append(f"  {level.location:<10} {level.quantity:>8}")
    return lines
