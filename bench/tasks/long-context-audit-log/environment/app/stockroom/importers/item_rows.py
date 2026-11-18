"""Item rows of an import file.

Columns (header names, any order, case-insensitive)::

    sku,name,category,unit,unit_cost,reorder_level

``category`` may be empty (no category), ``unit`` empty means ``ea`` and
``reorder_level`` empty means 0. Every row sets all editable fields of the item.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from stockroom.errors import ValidationError
from stockroom.importers.csv_reader import read_csv
from stockroom.validators import clean_new_item, normalize_code

ITEM_COLUMNS = ("sku", "name", "category", "unit", "unit_cost", "reorder_level")


@dataclass(frozen=True)
class ItemRow:
    row_number: int
    sku: str
    fields: dict


@dataclass(frozen=True)
class RowError:
    row_number: int
    message: str

    def __str__(self) -> str:
        return f"row {self.row_number}: {self.message}"


def parse_item_row(row_number: int, record: dict[str, str]) -> ItemRow | RowError:
    try:
        sku = normalize_code(record.get("sku", ""), "SKU")
        fields = clean_new_item(
            record.get("name"),
            record.get("unit_cost", ""),
            category=record.get("category") or None,
            unit=record.get("unit") or None,
            reorder_level=record.get("reorder_level") or 0,
        )
    except ValidationError as exc:
        return RowError(row_number, str(exc))
    return ItemRow(row_number, sku, fields)


def read_item_rows(path: Path) -> Iterator[ItemRow | RowError]:
    for row_number, record in read_csv(path, ITEM_COLUMNS):
        yield parse_item_row(row_number, record)
