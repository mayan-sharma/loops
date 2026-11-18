# Undo/redo in the notes editor loses and garbles text

Three bug reports against `editbuf.TextBuffer`, which all come down to its undo/redo handling:

1. **Ctrl+Z after typing a word only removes the last letter.** Type `hello` quickly, press undo:
   the text is `hell`, and pressing undo again does nothing. A typing group should be undone as a
   whole.
2. **Redo brings back text from an old timeline.** Paste `abc`, undo, type `X`, then redo: the
   old `abc` reappears next to the new text. Making a new edit must discard everything that could
   have been redone.
3. **The cursor jumps after undo.** Put the cursor after `world` in `hello world`, press backspace
   three times as one `backspace(3)` call, then undo: the text comes back but the cursor sits at
   `wo|rld` instead of `world|`, where it was before the edit.

Please fix all three. For clarity, here is how the buffer is meant to behave; the code in
`editbuf/buffer.py` and `editbuf/history.py` already follows this except for the bugs above.

**Cursor.** The cursor is an index between characters, `0 <= cursor <= len(text)`. A new
`TextBuffer(text)` has its cursor at `len(text)`.

- `type(s)` and `insert(s)` insert `s` at the cursor; the cursor moves to just after `s`.
- `backspace(n=1)` removes the up to `n` characters before the cursor; the cursor moves back by the
  number removed.
- `delete(n=1)` removes the up to `n` characters after the cursor; the cursor does not move.
- `replace(start, end, s)` replaces `text[start:end]` with `s` (`ValueError` unless
  `0 <= start <= end <= len(text)`); afterwards the cursor is at `start + len(s)`, wherever it was
  before.
- `move_to(pos)` moves the cursor (`ValueError` if out of range). It is not an edit.
- A call that neither removes nor inserts anything (`type("")`, `backspace()` at position 0,
  `replace(i, i, "")`, ...) is ignored completely.

**Undo steps.** Every edit is its own undo step, except typing: a `type()` call is merged into the
previous undo step when that step was also made by `type()`, the typing group has not been closed
since, and the previous `type()` call was less than `group_timeout` seconds earlier (measured with
the buffer's `clock`; a gap of exactly `group_timeout` starts a new step). The typing group is
closed by `commit_group()`, `move_to()`, `undo()`, `redo()` and by any other kind of edit
(`insert`, `backspace`, `delete`, `replace`).

**Undo and redo.**

- `undo()` reverts the most recent undo step completely (all the typing merged into it) and
  returns `True`. Afterwards the text is exactly what it was before that step, and the cursor is
  where it was immediately before the step's first edit. With nothing to undo it returns `False`
  and changes nothing.
- `redo()` re-applies the most recently undone step completely and returns `True`. Afterwards the
  text is what it was after that step, and the cursor is where it was immediately after the step's
  last edit. With nothing to redo it returns `False` and changes nothing.
- Any edit (but not an ignored call, `move_to()` or `commit_group()`) clears the redo history, so
  `can_redo` becomes `False`.
- Undo and redo can be repeated any number of times, in any order, through the whole history.
