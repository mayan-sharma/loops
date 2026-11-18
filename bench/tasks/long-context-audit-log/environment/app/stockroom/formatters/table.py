"""Plain-text tables with a header and a dashed rule."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    title: str
    width: int
    align: str = "left"  # "left" or "right"


def truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: max(width - 3, 0)] + "..."


def _cell(text: str, column: Column) -> str:
    text = truncate(str(text), column.width)
    return text.rjust(column.width) if column.align == "right" else text.ljust(column.width)


def render_row(columns: list[Column], values: list) -> str:
    return "  ".join(_cell(v, c) for c, v in zip(columns, values)).rstrip()


def render_table(columns: list[Column], rows: list[list], footer: list | None = None) -> list[str]:
    width = sum(c.width for c in columns) + 2 * (len(columns) - 1)
    lines = [render_row(columns, [c.title for c in columns]), "-" * width]
    lines += [render_row(columns, row) for row in rows]
    if footer is not None:
        lines += ["-" * width, render_row(columns, footer)]
    return lines
