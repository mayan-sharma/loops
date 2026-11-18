# Export skips or repeats events that share a timestamp

Our nightly audit export pages through `EventStore.list_page(...)` with `after=next_cursor`, and
the exported files don't match the store. Bursts of events logged in the same second are the
problem: when a page ends in the middle of such a burst, the rest of the burst is skipped.

```python
store = EventStore()
for i in range(1, 6):
    store.add(Event(id=i, actor="ana", action="update", created_at=1_700_000_000))

page = store.list_page(limit=2)                      # ids 1, 2
store.list_page(limit=2, after=page.next_cursor)     # [] -- ids 3, 4, 5 are lost
len(list(store.iter_all(page_size=2)))               # 2, should be 5
```

Paging backwards with `before=` is also broken: it returns the oldest events in the store
instead of the ones right before the cursor, so "previous page" jumps back to the start.

Please fix pagination as follows.

**Ordering.** Events are listed by `(created_at, id)` ascending: oldest first, and events with
the same `created_at` in increasing `id` order. That pair is an event's *position*.

**Cursors** encode a position. The token is the URL-safe base64 encoding (alphabet `A-Z a-z
0-9 - _`) of the ASCII text `"<created_at>|<id>"` with the trailing `=` padding removed:

```python
encode_cursor(Event(id=42, actor="ana", action="login", created_at=1700000000))
# == "MTcwMDAwMDAwMHw0Mg"   (base64 of "1700000000|42", no padding)
decode_cursor("MTcwMDAwMDAwMHw0Mg") == (1700000000, 42)
```

`auditlog.cursor.encode_cursor(event) -> str` and `auditlog.cursor.decode_cursor(token) ->
tuple[int, int]` (returning `(created_at, id)`) are the public helpers; both are also importable
from `auditlog`. `decode_cursor` must raise `auditlog.InvalidCursor` (already defined; it
subclasses `ValueError`) for any token that is not such a cursor, including: the empty string, a
token containing any character outside the URL-safe alphabet (for example `!`, space, `=` or
`%`), a token that does not base64-decode to ASCII text, and text that is not exactly two
non-negative decimal integers separated by one `|` (for example the old timestamp-only cursors,
`"abc|1"`, `"5|"` or `"1|2|3"`). `list_page` raises the same `InvalidCursor` when it gets such a
cursor. A cursor stays valid even if the event it was made from has been deleted; it only
describes a position.

**`list_page(limit=20, after=None, before=None) -> Page`:**

- no cursor: the first `limit` events.
- `after=c`: the first `limit` events whose position is strictly greater than `c`'s.
- `before=c`: the **last** `limit` events whose position is strictly smaller than `c`'s, i.e.
  the ones immediately before the cursor, still returned in ascending order.
- `next_cursor` is the cursor of the page's last event if any event in the store comes after
  it, otherwise `None`. `prev_cursor` is the cursor of the page's first event if any event in
  the store comes before it, otherwise `None`. A page with no events has both set to `None`.
- The existing argument checks stay: `limit` must be an `int` from 1 to 100, and passing both
  `after` and `before` raises `ValueError`.

So following `next_cursor` from the first page visits every event exactly once, in order, and
following `prev_cursor` from any page walks back the same pages. `iter_all()` must then return
every event exactly once. The rest of the API (`Event`, `Page`, `add`, `get`, `delete`, `len`)
stays as it is.
