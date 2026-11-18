import datetime as dt
import json

import pytest

from stockroom.clock import UTC, FixedClock
from stockroom.cli.main import main
from stockroom.config import load_settings
from stockroom.context import AppContext

NOW = "2024-05-06T14:30:00Z"


def item(sku, name, category, unit, cost, reorder, created="2024-03-01T08:00:00Z", updated=None):
    return {"sku": sku, "name": name, "category": category, "unit": unit, "unit_cost": cost,
            "reorder_level": reorder, "created_at": created, "updated_at": updated or created}


ITEMS = [
    item("BOLT-M8", "Hex bolt M8x40", "fasteners", "ea", 0.12, 200),
    item("BOX-S", "Shipping box small", "packing", "ea", 0.85, 100, "2024-03-04T10:15:00Z"),
    item("DRILL-18V", "Cordless drill 18V", "tools", "ea", 89.0, 2, "2024-03-12T09:00:00Z",
         "2024-04-02T16:45:00Z"),
    item("GLOVE-L", "Nitrile gloves size L", "safety", "box", 7.5, 10),
    item("LABEL-R", "Thermal labels 100x150", None, "pack", 12.4, 5, "2024-04-18T11:20:00Z"),
    item("NUT-M8", "Hex nut M8", "fasteners", "ea", 0.04, 300),
    item("TAPE-50", "Packing tape 50mm", "packing", "ea", 2.35, 24),
    item("WASHER-M8", "Flat washer M8", "fasteners", "ea", 0.02, 0),
]

LOCATIONS = [
    {"code": "A-01", "name": "Aisle A, shelf 1", "kind": "shelf", "capacity": 1000},
    {"code": "A-02", "name": "Aisle A, shelf 2", "kind": "shelf", "capacity": 600},
    {"code": "B-01", "name": "Bin row B, bin 1", "kind": "bin", "capacity": 200},
    {"code": "DOCK-1", "name": "Receiving dock", "kind": "dock", "capacity": None},
    {"code": "P-10", "name": "Pallet space 10", "kind": "pallet", "capacity": 2000},
]

STOCK = [
    {"sku": "BOLT-M8", "location": "A-01", "quantity": 340},
    {"sku": "BOLT-M8", "location": "B-01", "quantity": 60},
    {"sku": "BOX-S", "location": "P-10", "quantity": 400},
    {"sku": "DRILL-18V", "location": "A-02", "quantity": 3},
    {"sku": "GLOVE-L", "location": "A-02", "quantity": 8},
    {"sku": "LABEL-R", "location": "DOCK-1", "quantity": 12},
    {"sku": "NUT-M8", "location": "A-01", "quantity": 250},
    {"sku": "TAPE-50", "location": "A-02", "quantity": 30},
    {"sku": "WASHER-M8", "location": "B-01", "quantity": 120},
]

RESERVATIONS = [
    {"id": 1, "order": "SO-1040", "sku": "BOLT-M8", "quantity": 100, "created_at": "2024-05-02T10:00:00Z"},
    {"id": 2, "order": "SO-1041", "sku": "GLOVE-L", "quantity": 2, "created_at": "2024-05-03T15:30:00Z"},
]

CONFIG = {"currency_symbol": "$", "low_stock_margin": 0, "default_location_kind": "shelf",
          "audit_log": "audit.jsonl"}


def write_data_dir(directory, config=CONFIG):
    directory.mkdir(parents=True, exist_ok=True)
    for name, key, records in (("items.json", "items", ITEMS),
                               ("locations.json", "locations", LOCATIONS),
                               ("stock.json", "stock", STOCK),
                               ("reservations.json", "reservations", RESERVATIONS)):
        (directory / name).write_text(json.dumps({"version": 1, key: records}, indent=2),
                                      encoding="utf-8")
    if config is not None:
        (directory / "stockroom.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    return directory


def read_records(directory, name, key):
    return json.loads((directory / name).read_text(encoding="utf-8"))[key]


@pytest.fixture
def data_dir(tmp_path):
    return write_data_dir(tmp_path / "data")


@pytest.fixture
def make_data_dir(tmp_path):
    """make_data_dir(**settings): another data directory, with stockroom.json overrides;
    make_data_dir(config=None) leaves out stockroom.json."""

    def make(config=CONFIG, **overrides):
        if config is not None:
            config = dict(config, **overrides)
        return write_data_dir(tmp_path / "other", config)

    return make


@pytest.fixture
def ctx(data_dir):
    clock = FixedClock(dt.datetime(2024, 5, 6, 14, 30, tzinfo=UTC))
    return AppContext(load_settings(data_dir), clock=clock, actor="tester")


@pytest.fixture
def cli(data_dir, capsys):
    """Run the CLI against ``data_dir`` with the clock pinned; returns (status, out, err)."""

    def run(*args, actor=None, now=NOW):
        environ = {"STOCKROOM_NOW": now}
        if actor:
            environ["STOCKROOM_ACTOR"] = actor
        code = main(["--data-dir", str(data_dir), *args], environ)
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


@pytest.fixture
def records(data_dir):
    """records(name, key): the records of one data file."""
    return lambda name, key: read_records(data_dir, name, key)


@pytest.fixture
def audit_path(data_dir):
    return data_dir / "audit.jsonl"


@pytest.fixture
def audit(audit_path):
    """The audit entries written so far (an empty list when there is no log file)."""

    def read():
        if not audit_path.exists():
            return []
        return [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    return read
