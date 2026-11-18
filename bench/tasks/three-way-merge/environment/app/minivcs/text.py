"""Line handling shared by the diff, store and (future) merge code."""

from __future__ import annotations

from collections.abc import Iterable


def split_lines(text: str) -> list[str]:
    """Split ``text`` after every ``"\\n"``, keeping the newline on each line.

    A final line without a newline is kept as it is, and ``""`` gives ``[]``. Only
    ``"\\n"`` ends a line, so a CRLF file keeps the ``"\\r"`` at the end of each line.

    >>> split_lines("a\\nb\\n")
    ['a\\n', 'b\\n']
    >>> split_lines("a\\nb")
    ['a\\n', 'b']
    """
    if not text:
        return []
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def join_lines(lines: Iterable[str]) -> str:
    """The inverse of :func:`split_lines`."""
    return "".join(lines)


def ensure_newline(line: str) -> str:
    """``line`` with a trailing ``"\\n"`` added if it has none."""
    return line if line.endswith("\n") else line + "\n"


def count_lines(text: str) -> int:
    return len(split_lines(text))
