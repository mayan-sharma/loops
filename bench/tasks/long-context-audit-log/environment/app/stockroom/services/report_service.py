"""Read-only reports: low stock, stock value per location, stock per item."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from stockroom.models import Item

if TYPE_CHECKING:
    from stockroom.context import AppContext


@dataclass(frozen=True)
class LowStockLine:
    item: Item
    on_hand: int

    @property
    def shortfall(self) -> int:
        return max(self.item.reorder_level - self.on_hand, 0)


@dataclass(frozen=True)
class ValuationLine:
    location: str
    units: int
    value: float


@dataclass(frozen=True)
class ItemTotal:
    item: Item
    on_hand: int
    locations: int


class ReportService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def low_stock(self) -> list[LowStockLine]:
        """Items with a reorder level whose total stock is at or below it (plus the margin)."""
        margin = self.ctx.settings.low_stock_margin
        lines = []
        for item in self.ctx.items.all():
            if item.reorder_level <= 0:
                continue
            on_hand = self.ctx.stock.total_for_sku(item.sku)
            if on_hand <= item.reorder_level + margin:
                lines.append(LowStockLine(item, on_hand))
        return sorted(lines, key=lambda line: (-line.shortfall, line.item.sku))

    def valuation(self) -> tuple[list[ValuationLine], float]:
        """Units and value (at unit cost) per location, and the grand total value."""
        items = {item.sku: item for item in self.ctx.items.all()}
        lines = []
        for location in self.ctx.locations.all():
            levels = self.ctx.stock.levels(location=location.code)
            units = sum(level.quantity for level in levels)
            value = sum(items[level.sku].value(level.quantity) for level in levels
                        if level.sku in items)
            lines.append(ValuationLine(location.code, units, round(value, 2)))
        return lines, round(sum(line.value for line in lines), 2)

    def item_totals(self) -> list[ItemTotal]:
        totals = []
        for item in self.ctx.items.all():
            levels = self.ctx.stock.levels(sku=item.sku)
            totals.append(ItemTotal(item, sum(l.quantity for l in levels), len(levels)))
        return totals
