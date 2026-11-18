"""Bulk import of catalogue items from a CSV file (supplier price lists).

Valid rows are applied even when other rows are rejected; all changed items are written
with a single save at the end.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from stockroom.importers import ItemRow, RowError, read_item_rows
from stockroom.models import Item

if TYPE_CHECKING:
    from stockroom.context import AppContext


@dataclass
class ImportResult:
    file: str
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    rejected: list[RowError] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return len(self.created) + len(self.updated)


class ImportService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def import_items(self, path: Path) -> ImportResult:
        path = Path(path)
        result = ImportResult(file=path.name)
        existing = {item.sku: item for item in self.ctx.items.all()}
        now = self.ctx.timestamp()
        seen: dict[str, int] = {}
        to_save: list[Item] = []

        for row in read_item_rows(path):
            if isinstance(row, RowError):
                result.rejected.append(row)
                continue
            if row.sku in seen:
                result.rejected.append(
                    RowError(row.row_number, f"duplicate SKU {row.sku} (first on row {seen[row.sku]})")
                )
                continue
            seen[row.sku] = row.row_number
            self._apply(row, existing.get(row.sku), now, result, to_save)

        if to_save:
            self.ctx.items.save_many(to_save)
        return result

    def _apply(self, row: ItemRow, current: Item | None, now: str, result: ImportResult,
               to_save: list[Item]) -> None:
        if current is None:
            to_save.append(Item(sku=row.sku, **row.fields, created_at=now, updated_at=now))
            result.created.append(row.sku)
        elif current.differs(row.fields):
            to_save.append(current.with_changes(row.fields, updated_at=now))
            result.updated.append(row.sku)
        else:
            result.unchanged.append(row.sku)
