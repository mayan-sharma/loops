import random
import sqlite3
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

APP = Path.cwd()
SHOP_DB = APP / "data" / "shop.db"
MIGRATE = APP / "migrate.py"

# ---------------------------------------------------------------------------------------
# A deterministic schema-v1 database (the shipped data/shop.db is build_v1(path, 2024)).

V1_SCHEMA = """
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
    price REAL
);
CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    ordered_at  TEXT NOT NULL,
    shipped_at  TEXT,
    cancelled   INTEGER NOT NULL DEFAULT 0,
    total       REAL
);
CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity   INTEGER NOT NULL,
    unit_price REAL
);
CREATE INDEX idx_order_items_order_id ON order_items(order_id);
"""

FIRST = ["Olivia", "Liam", "Emma", "Noah", "Ava", "Mateo", "Sofia", "Lucas", "Mia", "Arjun",
         "Chen", "Fatima", "Kenji", "Ingrid", "Tomás", "Zoe", "Omar", "Priya", "Lars", "Amara"]
LAST = ["Smith", "Garcia", "Okafor", "Nguyen", "Müller", "Rossi", "Kowalski", "Tanaka",
        "O'Brien", "Haddad", "Silva", "Johansson", "Patel", "Dubois", "Kim", "Moreau"]
ODD_NAMES = [
    "Mary Ann Smith", "  Ana   Lima ", "Prince", "de la Cruz, Juan", "Nguyen,Thi",
    "Jean-Luc\tPicard", "Smith, John, Jr.", "Van Der Berg, Pieter", "Cher", "Ludwig van Beethoven",
    "  Okafor ,  Chidi  ", "Sung-min  Park",
]
PRODUCTS = ["Desk lamp", "Notebook A5", "Gel pens (10)", "Monitor stand", "USB-C cable",
            "Coffee mug", "Desk mat", "Stapler", "Sticky notes", "Laptop sleeve",
            "Webcam cover", "Cable ties", "Whiteboard", "Markers (4)", "Paper clips"]
TRICKY_PRICES = [1.005, 2.675, 0.125, 19.995, 4.5, 10.0, 0.07, 1234.565, 8.345, 0.285,
                 3.0, 12.345, 0.015, 99.995, 7.125]


def build_v1(path, seed, customers=60, products=40, orders=150):
    rng = random.Random(seed)
    con = sqlite3.connect(path)
    con.executescript(V1_SCHEMA)
    for cid in range(1, customers + 1):
        if cid % 5 == 0:
            name = ODD_NAMES[(cid // 5 - 1) % len(ODD_NAMES)]
        elif cid % 7 == 0:
            name = f"{rng.choice(LAST)}, {rng.choice(FIRST)}"
        else:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        roll = rng.random()
        user = "".join(ch for ch in name.lower() if ch.isalpha())[:10] or "user"
        if roll < 0.1:
            email = None
        elif roll < 0.18:
            email = ""
        elif roll < 0.35:
            email = f"  {user.upper()}{cid}@Example.COM "
        else:
            email = f"{user}{cid}@example.com"
        created = f"2023-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}T{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:00"
        con.execute("INSERT INTO customers VALUES (?, ?, ?, ?)", (cid, name, email, created))
    prices = {}
    for pid in range(1, products + 1):
        if pid <= len(TRICKY_PRICES):
            price = TRICKY_PRICES[pid - 1]
        else:
            price = round(rng.uniform(0.5, 250), rng.choice([2, 2, 2, 3]))
        prices[pid] = price
        name = f"{PRODUCTS[pid % len(PRODUCTS)]} #{pid}"
        con.execute("INSERT INTO products VALUES (?, ?, ?, ?)", (pid, f"SKU-{seed % 100:02d}{pid:04d}", name, price))
    item_id = 1
    for oid in range(1, orders + 1):
        month, day = rng.randint(1, 12), rng.randint(1, 28)
        ordered = f"2024-{month:02d}-{day:02d}T{rng.randint(8, 20):02d}:{rng.randint(0, 59):02d}:00"
        roll = rng.random()
        if roll < 0.45:
            shipped = f"2024-{month:02d}-{min(day + rng.randint(1, 3), 28):02d}T09:00:00"
        elif roll < 0.55:
            shipped = ""
        elif roll < 0.6:
            shipped = "   "
        else:
            shipped = None
        cancelled = 1 if rng.random() < 0.15 else 0
        total = 0.0
        lines = []
        for _ in range(rng.randint(1, 5)):
            pid = rng.randint(1, products)
            qty = rng.randint(1, 4)
            unit = prices[pid]
            if rng.random() < 0.2:
                unit = round(unit * 0.9, 3)  # discounted line
            total += unit * qty
            lines.append((item_id, oid, pid, qty, unit))
            item_id += 1
        if rng.random() < 0.1:
            total = round(total, 3) + 0.005
        con.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
                    (oid, rng.randint(1, customers), ordered, shipped, cancelled, total))
        con.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", lines)
    con.execute("PRAGMA user_version = 1")
    con.commit()
    con.execute("VACUUM")
    con.close()


# ---------------------------------------------------------------------------------------
# What schema v2 must contain, computed independently from a v1 database.

def cents(value):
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
    email = raw.strip().lower()
    return email or None


def status(shipped, cancelled):
    if cancelled:
        return "cancelled"
    if shipped is not None and shipped.strip():
        return "shipped"
    return "pending"


def expected_v2(v1_path):
    con = sqlite3.connect(v1_path)
    customers = [(cid, *split_name(name), clean_email(email), created)
                 for cid, name, email, created in con.execute("SELECT * FROM customers ORDER BY id")]
    products = [(pid, sku, name, cents(price))
                for pid, sku, name, price in con.execute("SELECT * FROM products ORDER BY id")]
    orders = [(oid, cust, ordered, shipped if shipped is not None and shipped.strip() else None,
               status(shipped, cancelled), cents(total))
              for oid, cust, ordered, shipped, cancelled, total in con.execute("SELECT * FROM orders ORDER BY id")]
    items = [(iid, oid, pid, qty, cents(unit))
             for iid, oid, pid, qty, unit in con.execute("SELECT * FROM order_items ORDER BY id")]
    con.close()
    return {"customers": customers, "products": products, "orders": orders, "order_items": items}


V2_COLUMNS = {
    # (name, declared type, notnull, pk)
    "customers": [("id", "INTEGER", 0, 1), ("first_name", "TEXT", 1, 0), ("last_name", "TEXT", 1, 0),
                  ("email", "TEXT", 0, 0), ("created_at", "TEXT", 1, 0)],
    "products": [("id", "INTEGER", 0, 1), ("sku", "TEXT", 1, 0), ("name", "TEXT", 1, 0),
                 ("price_cents", "INTEGER", 1, 0)],
    "orders": [("id", "INTEGER", 0, 1), ("customer_id", "INTEGER", 1, 0), ("ordered_at", "TEXT", 1, 0),
               ("shipped_at", "TEXT", 0, 0), ("status", "TEXT", 1, 0), ("total_cents", "INTEGER", 1, 0)],
    "order_items": [("id", "INTEGER", 0, 1), ("order_id", "INTEGER", 1, 0), ("product_id", "INTEGER", 1, 0),
                    ("quantity", "INTEGER", 1, 0), ("unit_price_cents", "INTEGER", 1, 0)],
}

V2_FOREIGN_KEYS = {
    "orders": {("customer_id", "customers", "id")},
    "order_items": {("order_id", "orders", "id"), ("product_id", "products", "id")},
}

V2_INDEXES = {"idx_orders_customer_id": ("orders", ["customer_id"]),
              "idx_order_items_order_id": ("order_items", ["order_id"])}


def rows(con, table):
    columns = ", ".join(c[0] for c in V2_COLUMNS[table])
    return [tuple(r) for r in con.execute(f"SELECT {columns} FROM {table} ORDER BY id")]


def dump(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("PRAGMA user_version").fetchone()[0], list(con.iterdump())
    finally:
        con.close()


def run_migrate(db):
    assert MIGRATE.is_file(), "migrate.py was not written"
    return subprocess.run([sys.executable, str(MIGRATE), str(db)], capture_output=True, text=True,
                          cwd=db.parent, timeout=120)


def check_schema(con):
    assert con.execute("PRAGMA user_version").fetchone()[0] == 2
    tables = sorted(r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"))
    assert tables == sorted(V2_COLUMNS)
    for table, columns in V2_COLUMNS.items():
        info = [(r[1], r[2].upper(), r[3], r[5]) for r in con.execute(f"PRAGMA table_info({table})")]
        assert info == columns, table
    for table, keys in V2_FOREIGN_KEYS.items():
        got = {(r[3], r[2], r[4]) for r in con.execute(f"PRAGMA foreign_key_list({table})")}
        assert got == keys, table
    for name, (table, cols) in V2_INDEXES.items():
        row = con.execute("SELECT tbl_name FROM sqlite_master WHERE type = 'index' AND name = ?",
                          (name,)).fetchone()
        assert row is not None and row[0] == table, name
        assert [r[2] for r in con.execute(f"PRAGMA index_info({name})")] == cols


def check_data(con, expected):
    for table, want in expected.items():
        got = rows(con, table)
        assert len(got) == len(want), table
        for g, w in zip(got, want):
            assert g == w, (table, g, w)


# ---------------------------------------------------------------------------------------
# The shipped database, migrated in place.

@pytest.fixture(scope="module")
def original_v1(tmp_path_factory):
    path = tmp_path_factory.mktemp("orig") / "shop_v1.db"
    build_v1(path, 2024)
    return path


@pytest.fixture
def shop():
    con = sqlite3.connect(SHOP_DB)
    yield con
    con.close()


def test_hidden_shop_db_is_version_2(shop):
    assert shop.execute("PRAGMA user_version").fetchone()[0] == 2


def test_hidden_shop_db_schema(shop):
    check_schema(shop)


def test_hidden_shop_db_customers(shop, original_v1):
    check_data(shop, {"customers": expected_v2(original_v1)["customers"]})


def test_hidden_shop_db_products(shop, original_v1):
    check_data(shop, {"products": expected_v2(original_v1)["products"]})


def test_hidden_shop_db_orders(shop, original_v1):
    check_data(shop, {"orders": expected_v2(original_v1)["orders"]})


def test_hidden_shop_db_order_items(shop, original_v1):
    check_data(shop, {"order_items": expected_v2(original_v1)["order_items"]})


def test_hidden_shop_db_spot_checks(shop):
    def customer(cid):
        return shop.execute("SELECT first_name, last_name, email FROM customers WHERE id = ?",
                            (cid,)).fetchone()
    assert customer(5) == ("Mary Ann", "Smith", customer(5)[2])
    assert customer(10)[:2] == ("Ana", "Lima")
    assert customer(15)[:2] == ("Prince", "")
    assert customer(20)[:2] == ("Juan", "de la Cruz")
    assert customer(25)[:2] == ("Thi", "Nguyen")
    assert customer(35)[:2] == ("John, Jr.", "Smith")
    price = dict(shop.execute("SELECT id, price_cents FROM products WHERE id <= 15"))
    assert [price[i] for i in range(1, 16)] == [101, 268, 13, 2000, 450, 1000, 7, 123457, 835, 29,
                                                300, 1235, 2, 10000, 713]


def test_hidden_shop_db_integrity(shop):
    assert shop.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert shop.execute("PRAGMA foreign_key_check").fetchall() == []


def test_hidden_status_check_constraint(tmp_path):
    copy = tmp_path / "copy.db"
    copy.write_bytes(SHOP_DB.read_bytes())
    con = sqlite3.connect(copy)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE orders SET status = 'lost' WHERE id = 1")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE products SET price_cents = NULL WHERE id = 1")
    con.close()


def test_hidden_rerun_on_shop_db_is_noop(tmp_path):
    copy = tmp_path / "shop.db"
    copy.write_bytes(SHOP_DB.read_bytes())
    before = dump(copy)
    proc = run_migrate(copy)
    assert proc.returncode == 0, proc.stderr
    assert dump(copy) == before


# ---------------------------------------------------------------------------------------
# migrate.py on fresh v1 databases.

@pytest.fixture
def fresh(tmp_path):
    path = tmp_path / "fresh.db"
    build_v1(path, 7, customers=75, products=30, orders=120)
    expected = expected_v2(path)
    return path, expected


def test_hidden_migrates_a_fresh_database(fresh):
    path, expected = fresh
    proc = run_migrate(path)
    assert proc.returncode == 0, proc.stderr
    con = sqlite3.connect(path)
    check_schema(con)
    check_data(con, expected)
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    con.close()


def test_hidden_second_run_is_noop(fresh):
    path, _ = fresh
    assert run_migrate(path).returncode == 0
    before = dump(path)
    proc = run_migrate(path)
    assert proc.returncode == 0, proc.stderr
    assert dump(path) == before


def test_hidden_edge_case_rows(tmp_path):
    path = tmp_path / "edge.db"
    con = sqlite3.connect(path)
    con.executescript(V1_SCHEMA)
    names = ["\tWei  Zhang\t", "Björk", "", "O'Neil,   Mary  Kate", "Smith,", ",Alex",
             "Anne-Marie   de  Vries"]
    for i, name in enumerate(names, start=1):
        con.execute("INSERT INTO customers VALUES (?, ?, ?, ?)",
                    (i, name, [" X@Y.ORG", "", None, "a@b.c", "  ", "Q@q.Q", "dv@x.nl"][i - 1],
                     "2024-01-01T00:00:00"))
    for pid, price in enumerate([0.005, 0.0049, 2.345, 1.115, 100, 0.0, 5.5551], start=1):
        con.execute("INSERT INTO products VALUES (?, ?, ?, ?)", (pid, f"E{pid}", f"P{pid}", price))
    orders = [(1, 1, "2024-02-01", "2024-02-02", 1, 1.115), (2, 2, "2024-02-01", "2024-02-03", 0, 2.345),
              (3, 3, "2024-02-01", " ", 0, 0.0), (4, 4, "2024-02-01", None, 1, 10),
              (5, 5, "2024-02-01", "", 0, 0.125)]
    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)
    con.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
                    [(1, 1, 4, 1, 1.115), (2, 2, 3, 1, 2.345), (3, 5, 1, 25, 0.005)])
    con.execute("PRAGMA user_version = 1")
    con.commit()
    con.close()
    proc = run_migrate(path)
    assert proc.returncode == 0, proc.stderr
    con = sqlite3.connect(path)
    assert rows(con, "customers") == [
        (1, "Wei", "Zhang", "x@y.org", "2024-01-01T00:00:00"),
        (2, "Björk", "", None, "2024-01-01T00:00:00"),
        (3, "", "", None, "2024-01-01T00:00:00"),
        (4, "Mary Kate", "O'Neil", "a@b.c", "2024-01-01T00:00:00"),
        (5, "", "Smith", None, "2024-01-01T00:00:00"),
        (6, "Alex", "", "q@q.q", "2024-01-01T00:00:00"),
        (7, "Anne-Marie de", "Vries", "dv@x.nl", "2024-01-01T00:00:00"),
    ]
    assert [r[3] for r in rows(con, "products")] == [1, 0, 235, 112, 10000, 0, 556]
    assert rows(con, "orders") == [
        (1, 1, "2024-02-01", "2024-02-02", "cancelled", 112),
        (2, 2, "2024-02-01", "2024-02-03", "shipped", 235),
        (3, 3, "2024-02-01", None, "pending", 0),
        (4, 4, "2024-02-01", None, "cancelled", 1000),
        (5, 5, "2024-02-01", None, "pending", 13),
    ]
    assert rows(con, "order_items") == [(1, 1, 4, 1, 112), (2, 2, 3, 1, 235), (3, 5, 1, 25, 1)]
    check_schema(con)
    con.close()


def test_hidden_null_money_aborts_without_changes(fresh):
    path, _ = fresh
    con = sqlite3.connect(path)
    con.execute("UPDATE order_items SET unit_price = NULL WHERE id = (SELECT MAX(id) FROM order_items)")
    con.commit()
    con.close()
    before = dump(path)
    proc = run_migrate(path)
    assert proc.returncode == 1
    assert dump(path) == before


def test_hidden_null_price_aborts_without_changes(fresh):
    path, _ = fresh
    con = sqlite3.connect(path)
    con.execute("UPDATE products SET price = NULL WHERE id = 30")
    con.commit()
    con.close()
    before = dump(path)
    assert run_migrate(path).returncode == 1
    assert dump(path) == before


@pytest.mark.parametrize("version", [0, 3])
def test_hidden_unknown_version_rejected(tmp_path, version):
    path = tmp_path / "other.db"
    build_v1(path, 11, customers=5, products=5, orders=5)
    con = sqlite3.connect(path)
    con.execute(f"PRAGMA user_version = {version}")
    con.commit()
    con.close()
    before = dump(path)
    assert run_migrate(path).returncode == 1
    assert dump(path) == before
