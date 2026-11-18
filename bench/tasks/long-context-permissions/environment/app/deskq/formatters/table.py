"""Plain-text tables with fixed or content-sized columns."""

from __future__ import annotations

from dataclasses import dataclass

from deskq.utils.text import truncate


@dataclass(frozen=True)
class Column:
    header: str
    width: int | None = None   # None: as wide as the widest cell
    align: str = "<"           # "<" left, ">" right


def render_table(columns: list[Column], rows: list[list[str]]) -> str:
    """Header, a dashed rule, then one line per row; trailing spaces stripped."""
    widths = []
    for index, column in enumerate(columns):
        if column.width is not None:
            widths.append(column.width)
        else:
            cells = [len(column.header), *(len(row[index]) for row in rows)]
            widths.append(max(cells))

    def line(cells: list[str]) -> str:
        parts = []
        for cell, column, width in zip(cells, columns, widths):
            parts.append(f"{truncate(cell, width):{column.align}{width}}")
        return "  ".join(parts).rstrip()

    out = [line([c.header for c in columns]), "-" * (sum(widths) + 2 * (len(widths) - 1))]
    out.extend(line(row) for row in rows)
    return "\n".join(out)
