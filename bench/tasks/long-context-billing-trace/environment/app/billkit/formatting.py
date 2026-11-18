"""Fixed-width tables for the terminal."""

from .money import format_amount


def table(headers, rows, numeric=()):
    """Render ``rows`` (lists of str) under ``headers``; columns in ``numeric`` are
    right-aligned, the rest left-aligned. Two spaces between columns."""
    widths = [len(h) for h in headers]
    for row in rows:
        widths = [max(w, len(cell)) for w, cell in zip(widths, row)]

    def fmt(cells):
        parts = [cell.rjust(w) if i in numeric else cell.ljust(w)
                 for i, (cell, w) in enumerate(zip(cells, widths))]
        return "  ".join(parts).rstrip()

    lines = [fmt(headers), "  ".join("-" * w for w in widths)]
    lines += [fmt(row) for row in rows]
    return "\n".join(lines) + "\n"


def money_cells(*cents):
    return [format_amount(c) for c in cents]
