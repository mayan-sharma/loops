Feature request for `stockroom`, our warehouse inventory tool (repo in `/app`): an
**audit trail** (STK-88). Last month's stock-take found 300 bolts missing and nobody
could say who moved what when. The setting for it (`audit_log` in `stockroom.json`,
`Settings.audit_log_path`) and the actor on the context (`--actor` /
`$STOCKROOM_ACTOR`) already exist, but nothing writes the log yet.

## What gets logged

Every operation that succeeds and changes data appends entries to the audit log. The
file is `Settings.audit_log_path`: the `audit_log` path from `stockroom.json`, relative
to the data directory, `audit.jsonl` when the key is absent. When `audit_log` is
`null`, nothing is logged and no file is written. Create the file (and its directory)
if it doesn't exist; never rewrite existing lines.

| action                | operation (CLI / service method)                                     | entity        | `id`                | `before`          | `after`           |
|-----------------------|-----------------------------------------------------------------------|---------------|---------------------|-------------------|-------------------|
| `item.create`         | `item add` / `ItemService.create`                                     | `item`        | SKU                 | `null`            | the new item      |
| `item.update`         | `item update` / `ItemService.update`                                  | `item`        | SKU                 | item before       | item after        |
| `item.delete`         | `item delete` / `ItemService.delete`                                  | `item`        | SKU                 | the deleted item  | `null`            |
| `location.create`     | `location add` / `LocationService.create`                             | `location`    | location code       | `null`            | the new location  |
| `location.update`     | `location update` / `LocationService.update`                          | `location`    | location code       | location before   | location after    |
| `location.delete`     | `location delete` / `LocationService.delete`                          | `location`    | location code       | the location      | `null`            |
| `stock.receive`       | `stock receive` / `StockService.receive`                              | `stock`       | `SKU@LOCATION`      | stock level before | stock level after |
| `stock.issue`         | `stock issue` / `StockService.issue`                                  | `stock`       | `SKU@LOCATION`      | stock level before | stock level after |
| `stock.count`         | `stock count` / `StockService.count`                                  | `stock`       | `SKU@LOCATION`      | stock level before | stock level after |
| `stock.move_out`      | `stock move` / `TransferService.move` (source location)               | `stock`       | `SKU@SOURCE`        | stock level before | stock level after |
| `stock.move_in`       | `stock move` / `TransferService.move` (destination location)          | `stock`       | `SKU@DESTINATION`   | stock level before | stock level after |
| `reservation.create`  | `reservation add` / `ReservationService.reserve`                      | `reservation` | reservation id, as a string (`"3"`) | `null` | the new reservation |
| `reservation.release` | `reservation release` / `ReservationService.release`                  | `reservation` | reservation id, as a string | the reservation | `null`        |
| `import.items`        | `import items` / `ImportService.import_items` (summary, see below)    | `import`      | the file's name (`pricelist.csv`) | `null` | the summary  |

- A move writes two entries, `stock.move_out` first, then `stock.move_in`.
- An **import** writes one `item.create` or `item.update` entry (exactly like the
  single-item ones) for every row that created or changed an item, in the order of the
  rows in the file, followed by one `import.items` entry whose `after` is
  `{"file": NAME, "created": N, "updated": N, "unchanged": N, "rejected": N}` (the same
  counts the command prints; `NAME` is the file's name without directories). Rejected
  rows and unchanged rows get no entry. An import that neither created nor updated
  anything writes nothing at all, not even the summary.
- **Nothing is logged for an operation that fails** (validation errors, unknown item or
  location, duplicate SKU, not enough stock, a full location, an item that still has
  stock, ...; anything that makes the CLI exit 1) or that changes nothing: an
  `item update` / `location update` where every value equals the current one, and a
  `stock count` that matches the books (the commands that print `no changes to ...` /
  `(no change)`). Read-only commands (`list`, `show`, `report`, `export`, ...) log
  nothing.
- Logging happens in the services, so an `AppContext` built in code logs the same way
  as the CLI does:
  `ctx = AppContext(load_settings(data_dir), clock=FixedClock(moment), actor="maria")`,
  then `ctx.item_service.create(...)`, `ctx.transfer_service.move(...)`, ...

## Entry format

The log is JSON Lines: one entry per line, each line exactly
`json.dumps(entry, ensure_ascii=False)` (default separators, `", "` and `": "`) followed
by `\n`. The keys, in this order:

- `seq`: an integer. 1 for the first entry of a missing or empty file; otherwise one
  more than the `seq` of the last non-empty line already in the file (existing logs
  are continued, whatever number they are at).
- `ts`: the context clock's current time as `YYYY-MM-DDTHH:MM:SSZ` (UTC, the same format
  `created_at` uses; `AppContext.timestamp()` produces it). The CLI's clock is pinned
  with `$STOCKROOM_NOW`.
- `actor`: the context's actor (`--actor NAME`, else `$STOCKROOM_ACTOR`, else `system`).
- `action`, `entity`, `id`: from the table (`id` is always a string).
- `before`, `after`: the record as it is stored in the data files, i.e. the model's
  `to_dict()` with its keys in that order, or `null` as the table says. Values keep
  their stored types: `unit_cost` is always a float (`89.0`, `0.12`), quantities,
  capacities, reorder levels and reservation ids are integers, an empty category or
  capacity is `null`. A stock level is `{"sku": ..., "location": ..., "quantity": N}`
  with `quantity` 0 when there was no stock (before a first receipt) or none is left
  (after issuing or moving everything).

## Examples

```
$ export STOCKROOM_NOW=2024-05-06T14:30:00Z STOCKROOM_ACTOR=maria
$ python -m stockroom item update TAPE-50 --cost 2.49
updated item TAPE-50
$ python -m stockroom --actor ken stock move BOLT-M8 A-01 B-01 15
moved 15 BOLT-M8 from A-01 to B-01 (A-01 now 325, B-01 now 75)
$ python -m stockroom location add C-01 "Cage 1" --kind bin --capacity 50
added location C-01
$ cat data/audit.jsonl
{"seq": 1, "ts": "2024-05-06T14:30:00Z", "actor": "maria", "action": "item.update", "entity": "item", "id": "TAPE-50", "before": {"sku": "TAPE-50", "name": "Packing tape 50mm", "category": "packing", "unit": "ea", "unit_cost": 2.35, "reorder_level": 24, "created_at": "2024-03-01T08:00:00Z", "updated_at": "2024-03-01T08:00:00Z"}, "after": {"sku": "TAPE-50", "name": "Packing tape 50mm", "category": "packing", "unit": "ea", "unit_cost": 2.49, "reorder_level": 24, "created_at": "2024-03-01T08:00:00Z", "updated_at": "2024-05-06T14:30:00Z"}}
{"seq": 2, "ts": "2024-05-06T14:30:00Z", "actor": "ken", "action": "stock.move_out", "entity": "stock", "id": "BOLT-M8@A-01", "before": {"sku": "BOLT-M8", "location": "A-01", "quantity": 340}, "after": {"sku": "BOLT-M8", "location": "A-01", "quantity": 325}}
{"seq": 3, "ts": "2024-05-06T14:30:00Z", "actor": "ken", "action": "stock.move_in", "entity": "stock", "id": "BOLT-M8@B-01", "before": {"sku": "BOLT-M8", "location": "B-01", "quantity": 60}, "after": {"sku": "BOLT-M8", "location": "B-01", "quantity": 75}}
{"seq": 4, "ts": "2024-05-06T14:30:00Z", "actor": "maria", "action": "location.create", "entity": "location", "id": "C-01", "before": null, "after": {"code": "C-01", "name": "Cage 1", "kind": "bin", "capacity": 50}}
```

An import of a price list that updates `BOX-S`, creates `BOX-M`, leaves `TAPE-50` as it
is and rejects one bad row ends with:

```
{"seq": 5, ..., "action": "item.update", "entity": "item", "id": "BOX-S", "before": {...}, "after": {...}}
{"seq": 6, ..., "action": "item.create", "entity": "item", "id": "BOX-M", "before": null, "after": {...}}
{"seq": 7, "ts": "2024-05-06T14:30:00Z", "actor": "maria", "action": "import.items", "entity": "import", "id": "pricelist.csv", "before": null, "after": {"file": "pricelist.csv", "created": 1, "updated": 1, "unchanged": 1, "rejected": 1}}
```

Command output, exit statuses and the data files stay exactly as they are today; please
keep the existing tests in `/app/tests` passing.
