"""Fixed-width plain-text tables."""

from __future__ import annotations

from dataclasses import dataclass

GAP = "  "


@dataclass(frozen=True)
class Column:
    header: str
    width: int
    align: str = "left"  # "left" or "right"

    def fit(self, cells: list[str]) -> int:
        """The width needed to show the header and every cell without cutting."""
        return max([self.width, len(self.header)] + [len(c) for c in cells])


def truncate(text: str, width: int) -> str:
    """Cut ``text`` to ``width`` characters, marking the cut with "~"."""
    if len(text) <= width:
        return text
    return text[: max(width - 1, 0)] + "~"


def _cell(text: str, width: int, align: str) -> str:
    return text.rjust(width) if align == "right" else text.ljust(width)


def render_table(
    columns: list[Column],
    rows: list[list[str]],
    footer: list[str] | None = None,
    truncate_first: bool = False,
) -> list[str]:
    """Render ``rows`` (lists of already-formatted strings) as lines of text.

    Columns grow to fit their widest cell, except the first column when
    ``truncate_first`` is set: then long labels are cut to the column's width
    instead. Trailing spaces are stripped. A footer row is separated from the body by
    a rule.
    """
    body = [list(r) for r in rows]
    if truncate_first:
        for row in body:
            row[0] = truncate(row[0], columns[0].width)
    all_rows = body + ([footer] if footer else [])
    widths = [col.fit([row[i] for row in all_rows]) for i, col in enumerate(columns)]
    if truncate_first:
        widths[0] = max(columns[0].width, len(columns[0].header))

    def line(cells: list[str]) -> str:
        parts = [_cell(cell, widths[i], columns[i].align) for i, cell in enumerate(cells)]
        return GAP.join(parts).rstrip()

    rule = "-" * (sum(widths) + len(GAP) * (len(widths) - 1))
    out = [line([c.header for c in columns]), rule]
    out.extend(line(row) for row in body)
    if footer:
        out.append(rule)
        out.append(line(footer))
    return out
