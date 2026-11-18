# editbuf

The text model behind the notes editor: a string, a cursor, and undo/redo. The UI layer
turns key presses into calls on a `TextBuffer` and re-renders `text` and `cursor`.

```python
from editbuf import TextBuffer

buf = TextBuffer("Hello")
buf.type(" world")      # keystrokes; consecutive typing is undone as one step
buf.move_to(0)
buf.insert(">> ")       # paste: always its own undo step
buf.undo()
buf.redo()
```

- `TextBuffer(text="", *, clock=time.monotonic, group_timeout=1.0)`
- editing: `type(text)`, `insert(text)`, `backspace(n=1)`, `delete(n=1)`,
  `replace(start, end, text)`
- cursor: `cursor`, `move_to(pos)`; history: `undo()`, `redo()`, `can_undo`, `can_redo`,
  `commit_group()`
- `editbuf/history.py` keeps the undo and redo stacks.

Pass a fake `clock` in tests instead of sleeping. Run the tests with `python -m pytest tests`.
