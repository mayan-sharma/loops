# stockroom

Inventory for our small warehouse: the item catalogue, storage locations, stock levels
and reservations for customer orders, kept in plain JSON files in a data directory.

```
python -m stockroom [--data-dir DIR] [--actor NAME] COMMAND ACTION ...

item add SKU NAME --cost X [--category C] [--unit U] [--reorder-level N]
item update SKU [--name] [--cost] [--category] [--unit] [--reorder-level]
item delete SKU | item list [--category C] | item show SKU
location add CODE NAME [--kind K] [--capacity N]
location update CODE [--name N] [--capacity N | --no-capacity]
location delete CODE | location list
stock receive|issue|count SKU LOCATION QTY
stock move SKU FROM TO QTY | stock show [--sku] [--location]
reservation add ORDER SKU QTY | reservation release ID | reservation list [--sku]
import items FILE.csv
export stock [--output FILE]
report low-stock|valuation|totals
```

Data directory: `--data-dir`, else `$STOCKROOM_DATA_DIR`, else `./data` (sample data in
`/app/data`). Settings live in `stockroom.json` in the data directory (see
`stockroom/config.py`).

Who is running the command: `--actor`, else `$STOCKROOM_ACTOR`, else `system`.
`$STOCKROOM_NOW` (e.g. `2024-05-01T09:30:00Z`) pins the clock, which is handy for
tests and for replaying a day's paperwork.

## Layout

- `stockroom/cli/` argument parsing and one module per command group
- `stockroom/context.py` the `AppContext` (settings, clock, actor, repositories, services)
- `stockroom/services/` the operations; all business rules live here
- `stockroom/repositories/` reading and writing the JSON files
- `stockroom/models/`, `stockroom/validators/`, `stockroom/importers/`, `stockroom/formatters/`

## Tests

```
python -m pytest
```
