"""The text model behind the notes editor: a string, a cursor, and undo/redo."""

from __future__ import annotations

import time
from typing import Callable

from .history import Edit, History


class TextBuffer:
    """Editable text with a cursor.

    The cursor is an index between characters: 0 is before the first character and
    ``len(text)`` is after the last one.

    ``type()`` is for keystrokes: consecutive typed text is undone as one step until the
    group is closed (see ``commit_group()``) or the user pauses for ``group_timeout``
    seconds. Every other edit is its own undo step.
    """

    def __init__(
        self,
        text: str = "",
        *,
        clock: Callable[[], float] = time.monotonic,
        group_timeout: float = 1.0,
    ) -> None:
        self._text = text
        self._cursor = len(text)
        self._clock = clock
        self._history = History(group_timeout)

    # -- state ---------------------------------------------------------------------------

    @property
    def text(self) -> str:
        return self._text

    @property
    def cursor(self) -> int:
        return self._cursor

    @property
    def can_undo(self) -> bool:
        return self._history.can_undo

    @property
    def can_redo(self) -> bool:
        return self._history.can_redo

    def move_to(self, pos: int) -> None:
        if not 0 <= pos <= len(self._text):
            raise ValueError(f"cursor position {pos} out of range 0..{len(self._text)}")
        self._history.close_group()
        self._cursor = pos

    def commit_group(self) -> None:
        """End the current typing group; the next typed text starts a new undo step."""
        self._history.close_group()

    # -- editing -------------------------------------------------------------------------

    def type(self, text: str) -> None:
        """Insert keystrokes at the cursor (merged with the previous ones for undo)."""
        if text:
            self._edit(self._cursor, self._cursor, text, typing=True)

    def insert(self, text: str) -> None:
        """Insert text at the cursor as its own undo step (paste, autocomplete...)."""
        if text:
            self._edit(self._cursor, self._cursor, text)

    def backspace(self, count: int = 1) -> None:
        """Delete up to ``count`` characters before the cursor."""
        start = max(0, self._cursor - count)
        if start < self._cursor:
            self._edit(start, self._cursor, "")

    def delete(self, count: int = 1) -> None:
        """Delete up to ``count`` characters after the cursor."""
        end = min(len(self._text), self._cursor + count)
        if end > self._cursor:
            self._edit(self._cursor, end, "", cursor_after=self._cursor)

    def replace(self, start: int, end: int, text: str) -> None:
        """Replace ``text[start:end]``; the cursor ends up after the new text."""
        if not 0 <= start <= end <= len(self._text):
            raise ValueError(f"range {start}..{end} out of range 0..{len(self._text)}")
        if start == end and not text:
            return
        self._edit(start, end, text)

    def _edit(
        self,
        start: int,
        end: int,
        text: str,
        *,
        typing: bool = False,
        cursor_after: int | None = None,
    ) -> None:
        if cursor_after is None:
            cursor_after = start + len(text)
        edit = Edit(start, self._text[start:end], text, self._cursor, cursor_after)
        if not typing:
            self._history.close_group()
        self._apply(edit)
        self._history.record(edit, typing=typing, now=self._clock())
        if not typing:
            self._history.close_group()

    def _apply(self, edit: Edit) -> None:
        end = edit.pos + len(edit.removed)
        self._text = self._text[: edit.pos] + edit.inserted + self._text[end:]
        self._cursor = edit.cursor_after

    def _revert(self, edit: Edit) -> None:
        end = edit.pos + len(edit.inserted)
        self._text = self._text[: edit.pos] + edit.removed + self._text[end:]
        self._cursor = edit.cursor_before

    # -- history -------------------------------------------------------------------------

    def undo(self) -> bool:
        """Revert the most recent undo step. Returns False if there is nothing to undo."""
        step = self._history.pop_undo()
        if step is None:
            return False
        for edit in reversed(step.edits):
            self._revert(edit)
        return True

    def redo(self) -> bool:
        """Re-apply the most recently undone step. Returns False if there is nothing to redo."""
        step = self._history.pop_redo()
        if step is None:
            return False
        for edit in step.edits:
            self._apply(edit)
        return True
