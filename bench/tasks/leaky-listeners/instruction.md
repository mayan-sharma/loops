The pricing dashboard server leaks memory: its resident size climbs all day until the
container is OOM-killed, roughly every 20 hours. The server is built on the `pulse`
package in `/app` (an event bus, a per-region price cache and the per-tab `Dashboard`).
Every browser tab gets a `Dashboard`; when the tab closes the server simply drops its
reference to it, and the dashboard, its `PriceBook` and everything they hold should then
be freed. They are not. You can see it with the soak script:

```
$ cd /app && python -m pulse.soak 300
rounds: 300
live dashboards: 300
live price books: 300
listeners: 600
history entries: 50
payloads alive: 600
```

After 300 simulated tabs on a bus with `history_size=50`, nothing but the bus and its
last 50 events should be alive (`live dashboards: 0`, `live price books: 0`,
`listeners: 0`, `history entries: 50`, `payloads alive: 50`).

Please find and fix the leaks in `pulse` so that it honours the contracts documented in
the module docstrings of `pulse/bus.py` and `pulse/pricing.py`. In short:

- `EventBus.subscribe` holds bound methods (`inspect.ismethod(callback)` is true)
  **weakly**: subscribing `obj.method` must not keep `obj` alive, and once `obj` has been
  garbage collected that subscription is no longer called by `publish` nor counted by
  `listener_count`. Every other callable (functions, lambdas, `functools.partial`,
  objects with `__call__`) stays held strongly until it is unsubscribed. Callbacks still
  run in subscription order, subscribing the same callback twice to a topic is still a
  no-op, and `unsubscribe(topic, obj.method)` still works with a fresh bound method.
- Each `EventBus` remembers only its own last `history_size` published events
  (`bus.history()` returns them oldest first as `(topic, payload)` pairs) and keeps no
  other reference to published events or payloads, so older payloads, and a bus that is
  no longer used, can be freed. `history_size=0` keeps nothing.
- `PriceBook.price(sku)` caches per book: for each SKU a book calls its own loader at
  most once until that book's `invalidate()`, which clears only that book's prices.
  Two books for the same region compare equal but never share cached prices, and a book
  that is no longer referenced is freed together with its cache.

Keep the public API (class names, constructor arguments, method names, return values)
as it is. The existing tests in `/app/tests` must keep passing. Standard library only.
