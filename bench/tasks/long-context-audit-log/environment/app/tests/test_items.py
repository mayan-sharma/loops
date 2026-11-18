import pytest

from conftest import NOW, read_records
from stockroom.errors import ConflictError, NotFoundError, StockError, ValidationError


def test_add_item(cli, data_dir):
    code, out, err = cli("item", "add", "cable-2m", "USB-C cable 2m", "--cost", "3.9",
                         "--category", "Electronics", "--reorder-level", "15")
    assert code == 0, err
    assert out == "added item CABLE-2M\n"
    stored = {r["sku"]: r for r in read_records(data_dir, "items.json", "items")}
    assert stored["CABLE-2M"] == {
        "sku": "CABLE-2M", "name": "USB-C cable 2m", "category": "electronics", "unit": "ea",
        "unit_cost": 3.9, "reorder_level": 15, "created_at": NOW, "updated_at": NOW,
    }


def test_items_file_stays_sorted(cli, data_dir):
    cli("item", "add", "AAA-1", "First", "--cost", "1")
    skus = [r["sku"] for r in read_records(data_dir, "items.json", "items")]
    assert skus == sorted(skus)
    assert skus[0] == "AAA-1"


def test_add_duplicate_item_fails(cli):
    code, out, err = cli("item", "add", "BOLT-M8", "Another bolt", "--cost", "0.2")
    assert code == 1
    assert out == ""
    assert err == "error: item 'BOLT-M8' already exists\n"


@pytest.mark.parametrize("cost, message", [
    ("-1", "unit cost must not be negative"),
    ("abc", "unit cost must be a number, not 'abc'"),
    ("0.125", "unit cost has more than 2 decimal places"),
])
def test_add_item_rejects_bad_cost(cli, cost, message):
    code, _, err = cli("item", "add", "X-1", "Thing", "--cost", cost)
    assert code == 1
    assert err == f"error: {message}\n"


def test_update_item(cli, data_dir):
    code, out, _ = cli("item", "update", "TAPE-50", "--cost", "2.49", "--reorder-level", "36")
    assert code == 0
    assert out == "updated item TAPE-50\n"
    stored = {r["sku"]: r for r in read_records(data_dir, "items.json", "items")}
    assert stored["TAPE-50"]["unit_cost"] == 2.49
    assert stored["TAPE-50"]["reorder_level"] == 36
    assert stored["TAPE-50"]["updated_at"] == NOW
    assert stored["TAPE-50"]["created_at"] == "2024-03-01T08:00:00Z"


def test_update_without_changes_writes_nothing(cli, data_dir):
    before = (data_dir / "items.json").read_text(encoding="utf-8")
    code, out, _ = cli("item", "update", "TAPE-50", "--cost", "2.35")
    assert code == 0
    assert out == "no changes to item TAPE-50\n"
    assert (data_dir / "items.json").read_text(encoding="utf-8") == before


def test_update_clears_category(ctx):
    item, changed = ctx.item_service.update("bolt-m8", category="")
    assert changed
    assert item.category is None


def test_delete_item_with_stock_is_refused(ctx):
    with pytest.raises(StockError, match="item BOLT-M8 still has 400 units in stock"):
        ctx.item_service.delete("BOLT-M8")


def test_delete_item_without_stock(ctx):
    ctx.stock_service.issue("LABEL-R", "DOCK-1", 12)
    item = ctx.item_service.delete("LABEL-R")
    assert item.sku == "LABEL-R"
    with pytest.raises(NotFoundError):
        ctx.item_service.get("LABEL-R")


def test_service_create_uses_context_clock(ctx):
    item = ctx.item_service.create("PEN-B", "Ballpoint pen", "0.3", unit="box")
    assert item.created_at == item.updated_at == "2024-05-06T14:30:00Z"
    assert item.unit == "box"


def test_create_conflict_and_validation(ctx):
    with pytest.raises(ConflictError):
        ctx.item_service.create("NUT-M8", "Nut", "0.1")
    with pytest.raises(ValidationError):
        ctx.item_service.create("bad sku!", "Nut", "0.1")
    with pytest.raises(ValidationError, match="unknown unit"):
        ctx.item_service.create("NUT-M9", "Nut", "0.1", unit="crate")


def test_show_item(cli):
    code, out, _ = cli("item", "show", "BOLT-M8")
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "SKU:           BOLT-M8"
    assert "On hand:       400" in lines
    assert lines[-2:] == ["  A-01            340", "  B-01             60"]


def test_list_items_by_category(cli):
    code, out, _ = cli("item", "list", "--category", "fasteners")
    assert code == 0
    rows = out.splitlines()[2:]
    assert [row.split()[0] for row in rows] == ["BOLT-M8", "NUT-M8", "WASHER-M8"]
