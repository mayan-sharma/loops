#!/usr/bin/env python3
"""Migrate the shop database from schema v1 to v2 (see docs/MIGRATION.md).

Usage: python migrate.py PATH
"""

import sqlite3
import sys
from decimal import ROUND_HALF_UP, Decimal

V2_SCHEMA = """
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
"""


class MigrationError(Exception):
    pass


def to_cents(value, where):
    if value is None:
        raise MigrationError(f"{where} is NULL")
    return int((Decimal(repr(float(value))) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def split_name(raw):
    name = " ".join(raw.split())
    if "," in name:
        last, first = name.split(",", 1)
        return first.strip(), last.strip()
    if " " in name:
        first, last = name.rsplit(" ", 1)
        return first, last
    return name, ""


def clean_email(raw):
    if raw is None:
        return None
    return raw.strip().lower() or None


def clean_shipped(raw):
    if raw is None or not raw.strip():
        return None
    return raw


def order_status(shipped, cancelled):
    if cancelled:
        return "cancelled"
    return "shipped" if shipped is not None else "pending"


def migrate(con):
    old = {}
    for table in ("customers", "products", "orders", "order_items"):
        old[table] = con.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()

    customers = [(cid, *split_name(name), clean_email(email), created)
                 for cid, name, email, created in old["customers"]]
    products = [(pid, sku, name, to_cents(price, f"products {pid} price"))
                for pid, sku, name, price in old["products"]]
    orders = []
    for oid, customer, ordered, shipped, cancelled, total in old["orders"]:
        shipped = clean_shipped(shipped)
        orders.append((oid, customer, ordered, shipped, order_status(shipped, cancelled),
                       to_cents(total, f"orders {oid} total")))
    items = [(iid, oid, pid, qty, to_cents(unit, f"order_items {iid} unit_price"))
             for iid, oid, pid, qty, unit in old["order_items"]]

    for table in ("order_items", "orders", "products", "customers"):
        con.execute(f"DROP TABLE {table}")
    for statement in V2_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)
    con.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers)
    con.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)
    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)
    con.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", items)
    con.execute("PRAGMA user_version = 2")


def main(argv):
    if len(argv) != 2:
        print("usage: python migrate.py PATH", file=sys.stderr)
        return 2
    con = sqlite3.connect(argv[1], isolation_level=None)
    try:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version == 2:
            print("already at schema v2, nothing to do")
            return 0
        if version != 1:
            print(f"error: unexpected schema version {version}", file=sys.stderr)
            return 1
        con.execute("BEGIN IMMEDIATE")
        try:
            migrate(con)
            con.execute("COMMIT")
        except (MigrationError, sqlite3.Error) as exc:
            con.execute("ROLLBACK")
            print(f"error: migration failed, nothing changed: {exc}", file=sys.stderr)
            return 1
    finally:
        con.close()
    print("migrated to schema v2")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
