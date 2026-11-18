"""Line diffs between two versions of a text."""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from .text import split_lines


@dataclass(frozen=True)
class Hunk:
    """Lines ``old[old_start:old_end]`` became ``new[new_start:new_end]``.

    ``tag`` is ``"replace"``, ``"delete"`` or ``"insert"`` (difflib's opcode names).
    """

    tag: str
    old_start: int
    old_end: int
    new_start: int
    new_end: int


def line_matcher(old_lines: list[str], new_lines: list[str]) -> difflib.SequenceMatcher:
    """The matcher every line diff in minivcs uses.

    ``autojunk`` is off: with it on, difflib ignores frequent lines (blank lines, ``}``)
    in files of 200+ lines, which gives surprising diffs.
    """
    return difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)


def diff_hunks(old: str, new: str) -> list[Hunk]:
    """The changed regions between ``old`` and ``new``, in order."""
    matcher = line_matcher(split_lines(old), split_lines(new))
    return [Hunk(tag, i1, i2, j1, j2)
            for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]


def diff_stats(old: str, new: str) -> tuple[int, int]:
    """``(added, removed)`` line counts."""
    added = removed = 0
    for hunk in diff_hunks(old, new):
        added += hunk.new_end - hunk.new_start
        removed += hunk.old_end - hunk.old_start
    return added, removed


def unified_diff(old: str, new: str, path: str = "file", context: int = 3) -> str:
    """A ``git diff``-style unified diff of one file ("" when nothing changed)."""
    old_lines = split_lines(old)
    new_lines = split_lines(new)
    out = []
    for line in difflib.unified_diff(old_lines, new_lines, f"a/{path}", f"b/{path}",
                                     n=context):
        if line.endswith("\n"):
            out.append(line)
        else:
            out.append(line + "\n\\ No newline at end of file\n")
    return "".join(out)
