"""Plain-text tables.

Each column is as wide as its widest cell (header included). Columns are separated by
two spaces, the header is underlined with dashes, and trailing spaces are stripped.
"""

from __future__ import annotations

from typing import Sequence

SEPARATOR = "  "


def column_widths(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[int]:
    widths = [len(header) for header in headers]
    for row in rows:
        if len(row) != len(headers):
            raise ValueError(f"row has {len(row)} cells, expected {len(headers)}")
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    return widths


def _format_row(cells: Sequence[str], widths: Sequence[int], align: str) -> str:
    parts = []
    for cell, width, how in zip(cells, widths, align):
        parts.append(cell.rjust(width) if how == "r" else cell.ljust(width))
    return SEPARATOR.join(parts).rstrip()


def render_table(headers: Sequence[str], rows: Sequence[Sequence[str]],
                 align: str | None = None) -> list[str]:
    """Lines of a table; ``align`` has one ``l`` or ``r`` per column (default all ``l``)."""
    align = align or "l" * len(headers)
    if len(align) != len(headers):
        raise ValueError("align must have one letter per column")
    widths = column_widths(headers, rows)
    lines = [_format_row(headers, widths, align),
             SEPARATOR.join("-" * width for width in widths)]
    lines.extend(_format_row(row, widths, align) for row in rows)
    return lines
