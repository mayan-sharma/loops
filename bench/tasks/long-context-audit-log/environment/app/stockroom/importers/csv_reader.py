"""Reading CSV files with a header row.

Row numbers are file line numbers as a spreadsheet shows them: the header is row 1, so
the first data row is row 2. Rows whose cells are all empty are skipped.
"""

from __future__ import annotations

import csv
from pathlib import Path

from stockroom.errors import StorageError, ValidationError


def read_csv(path: Path, required: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise StorageError(f"cannot read {path}: {exc.strerror or exc}") from None

    reader = csv.reader(text.splitlines())
    header = next(reader, None)
    if header is None:
        raise ValidationError(f"{path.name}: the file is empty")
    columns = [name.strip().lower() for name in header]
    missing = [name for name in required if name not in columns]
    if missing:
        raise ValidationError(f"{path.name}: missing column(s): {', '.join(missing)}")

    rows = []
    for row_number, cells in enumerate(reader, start=2):
        if not any(cell.strip() for cell in cells):
            continue
        padded = cells + [""] * (len(columns) - len(cells))
        rows.append((row_number, {name: padded[i].strip() for i, name in enumerate(columns)}))
    return rows
