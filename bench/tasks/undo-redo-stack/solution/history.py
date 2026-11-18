"""Undo/redo bookkeeping for TextBuffer."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Edit:
    """One primitive change: at ``pos``, ``removed`` was replaced by ``inserted``.

    ``cursor_before`` / ``cursor_after`` are the buffer's cursor just before and just after
    the change.
    """

    pos: int
    removed: str
    inserted: str
    cursor_before: int
    cursor_after: int


@dataclass
class Step:
    """What one undo() reverts: one edit, or several typed edits merged into a group."""

    edits: list[Edit] = field(default_factory=list)
    typing: bool = False
    last_typed: float = 0.0


class History:
    def __init__(self, group_timeout: float) -> None:
        self.group_timeout = group_timeout
        self._undo: list[Step] = []
        self._redo: list[Step] = []
        self._group_open = False

    def record(self, edit: Edit, *, typing: bool = False, now: float = 0.0) -> None:
        """Add ``edit`` as a new undo step, or merge it into the open typing group."""
        self._redo.clear()
        if typing and self._group_open and self._undo:
            last = self._undo[-1]
            if (
                last.typing
                and now - last.last_typed < self.group_timeout
                and edit.pos == last.edits[-1].cursor_after
            ):
                last.edits.append(edit)
                last.last_typed = now
                return
        self._undo.append(Step([edit], typing=typing, last_typed=now))
        self._group_open = typing

    def close_group(self) -> None:
        """The next typed edit starts a new undo step."""
        self._group_open = False

    def pop_undo(self) -> Step | None:
        self.close_group()
        if not self._undo:
            return None
        step = self._undo.pop()
        self._redo.append(step)
        return step

    def pop_redo(self) -> Step | None:
        self.close_group()
        if not self._redo:
            return None
        step = self._redo.pop()
        self._undo.append(step)
        return step

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
        self._group_open = False
