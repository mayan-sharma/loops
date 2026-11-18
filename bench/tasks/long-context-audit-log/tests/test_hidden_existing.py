"""The repository's existing tests (behaviour that must not change)."""

import json

import pytest

from stockroom.errors import ConflictError, NotFoundError, StockError, ValidationError

NOW = "2024-05-06T14:30:00Z"


def read_records(directory, name, key):
    return json.loads((directory / name).read_text(encoding="utf-8"))[key]


def quantities(data_dir):
    return {(r["sku"], r["location"]): r["quantity"]
            for r in read_records(data_dir, "stock.json", "stock")}


# --- from tests/test_items.py

def test_hidden_add_item(cli, data_dir):
    code, out, err = cli("item", "add", "cable-2m", "USB-C cable 2m", "--cost", "3.9",
                         "--category", "Electronics", "--reorder-level", "15")
    assert code == 0, err
    assert out == "added item CABLE-2M\n"
    stored = {r["sku"]: r for r in read_records(data_dir, "items.json", "items")}
    assert stored["CABLE-2M"] == {
        "sku": "CABLE-2M", "name": "USB-C cable 2m", "category": "electronics", "unit": "ea",
        "unit_cost": 3.9, "reorder_level": 15, "created_at": NOW, "updated_at": NOW,
    }


def test_hidden_items_file_stays_sorted(cli, data_dir):
    cli("item", "add", "AAA-1", "First", "--cost", "1")
    skus = [r["sku"] for r in read_records(data_dir, "items.json", "items")]
    assert skus == sorted(skus)
    assert skus[0] == "AAA-1"


def test_hidden_add_duplicate_item_fails(cli):
    code, out, err = cli("item", "add", "BOLT-M8", "Another bolt", "--cost", "0.2")
    assert code == 1
    assert out == ""
    assert err == "error: item 'BOLT-M8' already exists\n"


@pytest.mark.parametrize("cost, message", [
    ("-1", "unit cost must not be negative"),
    ("abc", "unit cost must be a number, not 'abc'"),
    ("0.125", "unit cost has more than 2 decimal places"),
])
def test_hidden_add_item_rejects_bad_cost(cli, cost, message):
    code, _, err = cli("item", "add", "X-1", "Thing", "--cost", cost)
    assert code == 1
    assert err == f"error: {message}\n"


def test_hidden_update_item(cli, data_dir):
    code, out, _ = cli("item", "update", "TAPE-50", "--cost", "2.49", "--reorder-level", "36")
    assert code == 0
    assert out == "updated item TAPE-50\n"
    stored = {r["sku"]: r for r in read_records(data_dir, "items.json", "items")}
    assert stored["TAPE-50"]["unit_cost"] == 2.49
    assert stored["TAPE-50"]["reorder_level"] == 36
    assert stored["TAPE-50"]["updated_at"] == NOW
    assert stored["TAPE-50"]["created_at"] == "2024-03-01T08:00:00Z"


def test_hidden_update_without_changes_writes_nothing(cli, data_dir):
    before = (data_dir / "items.json").read_text(encoding="utf-8")
    code, out, _ = cli("item", "update", "TAPE-50", "--cost", "2.35")
    assert code == 0
    assert out == "no changes to item TAPE-50\n"
    assert (data_dir / "items.json").read_text(encoding="utf-8") == before


def test_hidden_update_clears_category(ctx):
    item, changed = ctx.item_service.update("bolt-m8", category="")
    assert changed
    assert item.category is None


def test_hidden_delete_item_with_stock_is_refused(ctx):
    with pytest.raises(StockError, match="item BOLT-M8 still has 400 units in stock"):
        ctx.item_service.delete("BOLT-M8")


def test_hidden_delete_item_without_stock(ctx):
    ctx.stock_service.issue("LABEL-R", "DOCK-1", 12)
    item = ctx.item_service.delete("LABEL-R")
    assert item.sku == "LABEL-R"
    with pytest.raises(NotFoundError):
        ctx.item_service.get("LABEL-R")


def test_hidden_service_create_uses_context_clock(ctx):
    item = ctx.item_service.create("PEN-B", "Ballpoint pen", "0.3", unit="box")
    assert item.created_at == item.updated_at == "2024-05-06T14:30:00Z"
    assert item.unit == "box"


def test_hidden_create_conflict_and_validation(ctx):
    with pytest.raises(ConflictError):
        ctx.item_service.create("NUT-M8", "Nut", "0.1")
    with pytest.raises(ValidationError):
        ctx.item_service.create("bad sku!", "Nut", "0.1")
    with pytest.raises(ValidationError, match="unknown unit"):
        ctx.item_service.create("NUT-M9", "Nut", "0.1", unit="crate")


def test_hidden_show_item(cli):
    code, out, _ = cli("item", "show", "BOLT-M8")
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "SKU:           BOLT-M8"
    assert "On hand:       400" in lines
    assert lines[-2:] == ["  A-01            340", "  B-01             60"]


def test_hidden_list_items_by_category(cli):
    code, out, _ = cli("item", "list", "--category", "fasteners")
    assert code == 0
    rows = out.splitlines()[2:]
    assert [row.split()[0] for row in rows] == ["BOLT-M8", "NUT-M8", "WASHER-M8"]


# --- from tests/test_stock.py

def test_hidden_receive(cli, data_dir):
    code, out, _ = cli("stock", "receive", "NUT-M8", "A-01", "150")
    assert code == 0
    assert out == "received 150 NUT-M8 at A-01 (now 400)\n"
    assert quantities(data_dir)[("NUT-M8", "A-01")] == 400


def test_hidden_receive_new_row(cli, data_dir):
    code, out, _ = cli("stock", "receive", "glove-l", "dock-1", "5")
    assert code == 0
    assert out == "received 5 GLOVE-L at DOCK-1 (now 5)\n"
    assert quantities(data_dir)[("GLOVE-L", "DOCK-1")] == 5


def test_hidden_receive_respects_capacity(cli, data_dir):
    code, out, err = cli("stock", "receive", "WASHER-M8", "B-01", "21")
    assert code == 1
    assert out == ""
    assert err == "error: location B-01 has room for 20 more units\n"
    assert quantities(data_dir)[("WASHER-M8", "B-01")] == 120


def test_hidden_issue_insufficient(cli):
    code, _, err = cli("stock", "issue", "DRILL-18V", "A-02", "4")
    assert code == 1
    assert err == "error: insufficient stock of DRILL-18V at A-02: 3 on hand, 4 requested\n"


def test_hidden_issue_to_zero_removes_row(cli, data_dir):
    code, out, _ = cli("stock", "issue", "DRILL-18V", "A-02", "3")
    assert code == 0
    assert out == "issued 3 DRILL-18V from A-02 (now 0)\n"
    assert ("DRILL-18V", "A-02") not in quantities(data_dir)


def test_hidden_count(cli, data_dir):
    code, out, _ = cli("stock", "count", "TAPE-50", "A-02", "27")
    assert code == 0
    assert out == "counted TAPE-50 at A-02: 27 (was 30)\n"
    assert quantities(data_dir)[("TAPE-50", "A-02")] == 27


def test_hidden_count_matching_books(cli, data_dir):
    before = (data_dir / "stock.json").read_text(encoding="utf-8")
    code, out, _ = cli("stock", "count", "TAPE-50", "A-02", "30")
    assert code == 0
    assert out == "counted TAPE-50 at A-02: 30 (no change)\n"
    assert (data_dir / "stock.json").read_text(encoding="utf-8") == before


def test_hidden_move(cli, data_dir):
    code, out, _ = cli("stock", "move", "BOLT-M8", "A-01", "B-01", "15")
    assert code == 0
    assert out == "moved 15 BOLT-M8 from A-01 to B-01 (A-01 now 325, B-01 now 75)\n"
    q = quantities(data_dir)
    assert q[("BOLT-M8", "A-01")] == 325
    assert q[("BOLT-M8", "B-01")] == 75


def test_hidden_move_checks_destination_capacity(ctx, data_dir):
    with pytest.raises(StockError, match="location B-01 has room for 20 more units"):
        ctx.transfer_service.move("BOLT-M8", "A-01", "B-01", 30)
    assert quantities(data_dir)[("BOLT-M8", "A-01")] == 340


def test_hidden_move_same_location(ctx):
    with pytest.raises(ValidationError, match="same location"):
        ctx.transfer_service.move("BOLT-M8", "A-01", "a-01", 1)


def test_hidden_unknown_location(ctx):
    with pytest.raises(NotFoundError, match="no location 'Z-99'"):
        ctx.stock_service.receive("BOLT-M8", "Z-99", 1)


def test_hidden_bad_quantity(cli):
    code, _, err = cli("stock", "receive", "BOLT-M8", "A-01", "0")
    assert code == 1
    assert err == "error: quantity must be a positive whole number, not '0'\n"


def test_hidden_locations(cli, data_dir):
    assert cli("location", "add", "c-01", "Cage 1", "--kind", "bin", "--capacity", "50")[1] == \
        "added location C-01\n"
    stored = {r["code"]: r for r in read_records(data_dir, "locations.json", "locations")}
    assert stored["C-01"] == {"code": "C-01", "name": "Cage 1", "kind": "bin", "capacity": 50}
    code, _, err = cli("location", "update", "B-01", "--capacity", "100")
    assert code == 1
    assert err == "error: location B-01 holds 180 units; capacity 100 is too small\n"
    assert cli("location", "update", "B-01", "--no-capacity")[1] == "updated location B-01\n"
    code, _, err = cli("location", "delete", "A-02")
    assert code == 1
    assert err == "error: location A-02 is not empty (41 units)\n"
    assert cli("location", "delete", "C-01")[1] == "deleted location C-01\n"


def test_hidden_reserve_and_release(cli, data_dir):
    code, out, _ = cli("reservation", "add", "so-1050", "BOLT-M8", "250")
    assert code == 0
    assert out == "reserved 250 BOLT-M8 for order SO-1050 (reservation 3)\n"
    code, _, err = cli("reservation", "add", "SO-1051", "BOLT-M8", "51")
    assert code == 1
    assert err == "error: only 50 units of BOLT-M8 available\n"
    assert cli("reservation", "release", "1")[1] == "released reservation 1\n"
    ids = [r["id"] for r in read_records(data_dir, "reservations.json", "reservations")]
    assert ids == [2, 3]
    code, _, err = cli("reservation", "release", "1")
    assert code == 1
    assert err == "error: no reservation 1\n"


def test_hidden_delete_item_with_reservation_is_refused(ctx):
    ctx.stock_service.issue("GLOVE-L", "A-02", 8)
    with pytest.raises(StockError, match="item GLOVE-L has open reservations"):
        ctx.item_service.delete("GLOVE-L")


def test_hidden_export_stock(cli):
    code, out, _ = cli("export", "stock")
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "sku,name,location,quantity,unit_cost,value"
    assert lines[1] == "BOLT-M8,Hex bolt M8x40,A-01,340,0.12,40.80"
    assert len(lines) == 10


# --- from tests/test_import_and_reports.py

CSV = (
    "sku,name,category,unit,unit_cost,reorder_level\n"
    "TAPE-50,Packing tape 50mm,packing,ea,2.35,24\n"          # unchanged
    "BOX-S,Shipping box small,packing,ea,0.79,120\n"          # updated
    "BOX-M,Shipping box medium,packing,ea,1.15,80\n"          # created
    "BAD SKU,Broken,packing,ea,1,1\n"                         # rejected
    "\n"
    "BOX-M,Shipping box medium again,packing,ea,1.20,80\n"    # duplicate
    "CLIP-25,Binder clip 25mm,,box,4.10,\n"                   # created
)


def test_hidden_import_items(cli, data_dir, tmp_path):
    path = tmp_path / "pricelist.csv"
    path.write_text(CSV, encoding="utf-8")
    code, out, err = cli("import", "items", str(path))
    assert code == 0, err
    assert out.splitlines() == [
        "row 5: invalid SKU 'BAD SKU' (letters, digits and '-', at most 20 characters)",
        "row 7: duplicate SKU BOX-M (first on row 4)",
        "imported pricelist.csv: 2 created, 1 updated, 1 unchanged, 2 rejected",
    ]
    stored = {r["sku"]: r for r in read_records(data_dir, "items.json", "items")}
    assert stored["BOX-S"]["unit_cost"] == 0.79
    assert stored["BOX-S"]["updated_at"] == NOW
    assert stored["CLIP-25"] == {
        "sku": "CLIP-25", "name": "Binder clip 25mm", "category": None, "unit": "box",
        "unit_cost": 4.1, "reorder_level": 0, "created_at": NOW, "updated_at": NOW,
    }
    assert stored["TAPE-50"]["updated_at"] == "2024-03-01T08:00:00Z"


def test_hidden_import_missing_column(cli, tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("sku,name\nX-1,Thing\n", encoding="utf-8")
    code, out, err = cli("import", "items", str(path))
    assert code == 1
    assert out == ""
    assert err == "error: bad.csv: missing column(s): category, unit, unit_cost, reorder_level\n"


def test_hidden_low_stock_report(cli):
    code, out, _ = cli("report", "low-stock")
    assert code == 0
    assert [line.split()[0] for line in out.splitlines()[2:]] == ["NUT-M8", "GLOVE-L"]


def test_hidden_valuation_report(cli):
    code, out, _ = cli("report", "valuation")
    assert code == 0
    lines = out.splitlines()
    assert lines[2] == "A-01             590        $50.80"
    assert lines[-1] == "Total           1223       $946.70"


def test_hidden_unknown_now_is_rejected(data_dir, capsys):
    from stockroom.cli.main import main

    code = main(["--data-dir", str(data_dir), "item", "list"], {"STOCKROOM_NOW": "yesterday"})
    assert code == 1
    assert "invalid timestamp 'yesterday'" in capsys.readouterr().err


def test_hidden_actor_must_be_one_word(cli):
    code, _, err = cli("--actor", "two words", "item", "list")
    assert code == 1
    assert err == "error: invalid actor 'two words' (one word, at most 40 characters)\n"
