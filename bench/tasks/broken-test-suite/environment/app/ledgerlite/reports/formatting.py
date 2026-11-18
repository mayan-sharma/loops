"""Text helpers shared by the reports (moved here from ledgerlite/formatting.py)."""

from __future__ import annotations

import re

from ledgerlite.money import Money

_SPACES = re.compile(r"\s+")


def format_money(amount: Money, accounting: bool = True) -> str:
    """1234.5 -> "1,234.50"; negatives as "(1,234.50)" (or "-1,234.50")."""
    whole, frac = divmod(abs(amount.cents), 100)
    body = f"{whole:,}.{frac:02d}"
    if amount.cents < 0:
        return f"({body})" if accounting else f"-{body}"
    return body


def squash_whitespace(text: str) -> str:
    """Collapse runs of whitespace into single spaces and strip the ends."""
    return _SPACES.sub(" ", text).strip()


def truncate(text: str, width: int) -> str:
    """Shorten text to `width` characters, ending with "..." when cut."""
    if len(text) <= width:
        return text
    if width <= 3:
        return text[:width]
    return text[: width - 3] + "..."


def table(headers: list[str], rows: list[list[str]], align: str) -> str:
    """Render a plain-text table. `align` holds one "l" or "r" per column."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def line(cells: list[str]) -> str:
        parts = []
        for cell, width, how in zip(cells, widths, align):
            parts.append(cell.ljust(width) if how == "l" else cell.rjust(width))
        return "  ".join(parts).rstrip()

    out = [line(headers), "  ".join("-" * w for w in widths)]
    out.extend(line(row) for row in rows)
    return "\n".join(out)
