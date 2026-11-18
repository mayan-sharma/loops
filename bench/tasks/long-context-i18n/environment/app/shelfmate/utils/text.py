"""Text helpers used by the formatters and the services."""

from __future__ import annotations

ELLIPSIS = "..."


def truncate(text: str, width: int) -> str:
    """Shorten ``text`` to at most ``width`` characters, marking the cut with ``...``."""
    if width < len(ELLIPSIS):
        raise ValueError("width too small")
    if len(text) <= width:
        return text
    return text[: width - len(ELLIPSIS)].rstrip() + ELLIPSIS


def normalize_space(text: str) -> str:
    """Collapse runs of whitespace and strip both ends."""
    return " ".join(text.split())


def sort_key(text: str) -> str:
    """Case-insensitive key for sorting titles and names."""
    return text.casefold()
