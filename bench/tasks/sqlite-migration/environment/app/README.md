# shop-data

Order data for the shop, as a SQLite database.

- `data/shop.db`: the production snapshot (schema v1, `PRAGMA user_version = 1`).
- `docs/MIGRATION.md`: the v1 -> v2 schema change finance signed off on.

Inspect it with Python's `sqlite3` module, e.g.

```
python -c "import sqlite3; print(sqlite3.connect('data/shop.db').execute('select count(*) from orders').fetchone())"
```
