# Shop database: schema v1 to v2

The shop database is a SQLite file. Its schema version is stored in
`PRAGMA user_version`: `1` for the current schema, `2` after this migration.

## Schema v1 (current)

```sql
CREATE TABLE customers (
    id            INTEGER PRIMARY KEY,
    customer_name TEXT NOT NULL,
    email         TEXT,
    created_at    TEXT NOT NULL
);
CREATE TABLE products (
    id    INTEGER PRIMARY KEY,
    sku   TEXT NOT NULL UNIQUE,
    name  TEXT NOT NULL,
    price REAL                 -- dollars
);
CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    ordered_at  TEXT NOT NULL,
    shipped_at  TEXT,
    cancelled   INTEGER NOT NULL DEFAULT 0,
    total       REAL           -- dollars
);
CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity   INTEGER NOT NULL,
    unit_price REAL            -- dollars
);
CREATE INDEX idx_order_items_order_id ON order_items(order_id);
```

## Schema v2 (target)

After the migration the database contains exactly these four tables, with these
columns in this order, these constraints, and these two indexes (no leftover temporary
tables):

```sql
CREATE TABLE customers (
    id         INTEGER PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name  TEXT NOT NULL,
    email      TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE products (
    id          INTEGER PRIMARY KEY,
    sku         TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    price_cents INTEGER NOT NULL
);
CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    ordered_at  TEXT NOT NULL,
    shipped_at  TEXT,
    status      TEXT NOT NULL CHECK (status IN ('pending', 'shipped', 'cancelled')),
    total_cents INTEGER NOT NULL
);
CREATE TABLE order_items (
    id               INTEGER PRIMARY KEY,
    order_id         INTEGER NOT NULL REFERENCES orders(id),
    product_id       INTEGER NOT NULL REFERENCES products(id),
    quantity         INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);
CREATE INDEX idx_orders_customer_id ON orders(customer_id);
CREATE INDEX idx_order_items_order_id ON order_items(order_id);
```

and `PRAGMA user_version = 2`.

Every row keeps its `id`; no rows are added or removed. Columns not mentioned below
(`created_at`, `sku`, `name`, `customer_id`, `ordered_at`, `order_id`, `product_id`,
`quantity`) are copied unchanged.

## Data rules

### Names: `customer_name` to `first_name` / `last_name`

1. Normalise whitespace: split the name on any whitespace and join the pieces with
   single spaces (this also removes leading and trailing whitespace).
2. If the result contains a comma, it is "Last, First": `last_name` is the text before
   the **first** comma and `first_name` is the text after it, each with surrounding
   spaces removed. (`"de la Cruz, Juan"` gives first `Juan`, last `de la Cruz`;
   `"Smith, John, Jr."` gives first `John, Jr.`, last `Smith`.)
3. Otherwise, if it contains a space, `first_name` is everything before the **last**
   space and `last_name` is the last word. (`"Mary Ann Smith"` gives first `Mary Ann`,
   last `Smith`.)
4. Otherwise `first_name` is the whole (possibly empty) name and `last_name` is the
   empty string.

### Email

Remove surrounding whitespace and lower-case it. If that leaves an empty string, store
`NULL`. `NULL` stays `NULL`.

### Money: dollars (REAL) to cents (INTEGER)

`products.price` becomes `price_cents`, `orders.total` becomes `total_cents`, and
`order_items.unit_price` becomes `unit_price_cents`. All amounts are non-negative.

Convert each amount exactly, the way finance reads it: take the decimal number the
stored value prints as in its shortest round-trip form (Python's `repr(value)`, e.g.
`2.675`, not the binary approximation `2.67499999...`), multiply by 100, and round to a
whole number of cents with halves rounded **up**. So `2.675` becomes `268`, `0.125`
becomes `13`, `1.005` becomes `101`, and `19.99` becomes `1999`. Values with more than
three decimals follow the same rule (`5.5551` becomes `556`).

Do not recompute totals from the items; convert the stored `total`.

### Orders: `shipped_at` and `status`

- `shipped_at`: an empty or whitespace-only string becomes `NULL`; other values are
  kept as they are.
- `status` (replaces `cancelled`):
  - `'cancelled'` if `cancelled` is 1 (even if the order has a ship date);
  - otherwise `'shipped'` if `shipped_at` (after the rule above) is not `NULL`;
  - otherwise `'pending'`.

## Running the migration

`python migrate.py PATH` migrates the database at `PATH`.

- Version 1: migrate, set the version to 2, exit with status 0.
- Version 2: already migrated. Change nothing and exit with status 0, so the script is
  safe to run any number of times.
- Any other version: print an error to stderr, change nothing, exit with status 1.

The migration is all-or-nothing. If any row can't be migrated (in particular a `NULL`
`price`, `total` or `unit_price`), print an error to stderr and exit with status 1,
leaving the database exactly as it was (still version 1).
