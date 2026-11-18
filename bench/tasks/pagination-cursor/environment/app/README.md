# auditlog

In-memory store for audit events with cursor pagination, used by the export endpoint
(`GET /audit/events?limit=50&after=<cursor>`), which hands `Page.next_cursor` /
`Page.prev_cursor` back to clients as opaque strings.

```python
from auditlog import Event, EventStore

store = EventStore()
store.add(Event(id=1, actor="ana", action="login", created_at=1_700_000_000))
store.add(Event(id=2, actor="ben", action="logout", created_at=1_700_000_005))

page = store.list_page(limit=1)
page.items           # [Event(id=1, ...)]
page.next_cursor     # opaque string, or None on the last page
store.list_page(limit=1, after=page.next_cursor).items   # [Event(id=2, ...)]

list(store.iter_all(page_size=100))   # every event, oldest first
```

Events are listed oldest first. `created_at` is a Unix timestamp in whole seconds; `id` is a
positive integer that is unique within a store.

## API

- `EventStore.add(event)`, `get(id)`, `delete(id)`, `len(store)`.
- `EventStore.list_page(limit=20, after=None, before=None) -> Page` returns up to `limit`
  events (`1 <= limit <= 100`, else `ValueError`) after or before a cursor; passing both
  `after` and `before` raises `ValueError`.
- `Page(items, next_cursor, prev_cursor)`: `next_cursor` is set when there are events after
  the page, `prev_cursor` when there are events before it.
- `EventStore.iter_all(page_size=50)` walks all pages with `next_cursor`.
- `encode_cursor(event)` / `decode_cursor(token)` in `auditlog.cursor`.

## Development

Run the tests with `python -m pytest tests`.
