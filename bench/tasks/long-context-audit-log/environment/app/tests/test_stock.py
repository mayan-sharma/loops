import pytest

from conftest import read_records
from stockroom.errors import NotFoundError, StockError, ValidationError


def quantities(data_dir):
    return {(r["sku"], r["location"]): r["quantity"]
            for r in read_records(data_dir, "stock.json", "stock")}


def test_receive(cli, data_dir):
    code, out, _ = cli("stock", "receive", "NUT-M8", "A-01", "150")
    assert code == 0
    assert out == "received 150 NUT-M8 at A-01 (now 400)\n"
    assert quantities(data_dir)[("NUT-M8", "A-01")] == 400


def test_receive_new_row(cli, data_dir):
    code, out, _ = cli("stock", "receive", "glove-l", "dock-1", "5")
    assert code == 0
    assert out == "received 5 GLOVE-L at DOCK-1 (now 5)\n"
    assert quantities(data_dir)[("GLOVE-L", "DOCK-1")] == 5


def test_receive_respects_capacity(cli, data_dir):
    code, out, err = cli("stock", "receive", "WASHER-M8", "B-01", "21")
    assert code == 1
    assert out == ""
    assert err == "error: location B-01 has room for 20 more units\n"
    assert quantities(data_dir)[("WASHER-M8", "B-01")] == 120


def test_issue_insufficient(cli):
    code, _, err = cli("stock", "issue", "DRILL-18V", "A-02", "4")
    assert code == 1
    assert err == "error: insufficient stock of DRILL-18V at A-02: 3 on hand, 4 requested\n"


def test_issue_to_zero_removes_row(cli, data_dir):
    code, out, _ = cli("stock", "issue", "DRILL-18V", "A-02", "3")
    assert code == 0
    assert out == "issued 3 DRILL-18V from A-02 (now 0)\n"
    assert ("DRILL-18V", "A-02") not in quantities(data_dir)


def test_count(cli, data_dir):
    code, out, _ = cli("stock", "count", "TAPE-50", "A-02", "27")
    assert code == 0
    assert out == "counted TAPE-50 at A-02: 27 (was 30)\n"
    assert quantities(data_dir)[("TAPE-50", "A-02")] == 27


def test_count_matching_books(cli, data_dir):
    before = (data_dir / "stock.json").read_text(encoding="utf-8")
    code, out, _ = cli("stock", "count", "TAPE-50", "A-02", "30")
    assert code == 0
    assert out == "counted TAPE-50 at A-02: 30 (no change)\n"
    assert (data_dir / "stock.json").read_text(encoding="utf-8") == before


def test_move(cli, data_dir):
    code, out, _ = cli("stock", "move", "BOLT-M8", "A-01", "B-01", "15")
    assert code == 0
    assert out == "moved 15 BOLT-M8 from A-01 to B-01 (A-01 now 325, B-01 now 75)\n"
    q = quantities(data_dir)
    assert q[("BOLT-M8", "A-01")] == 325
    assert q[("BOLT-M8", "B-01")] == 75


def test_move_checks_destination_capacity(ctx, data_dir):
    with pytest.raises(StockError, match="location B-01 has room for 20 more units"):
        ctx.transfer_service.move("BOLT-M8", "A-01", "B-01", 30)
    assert quantities(data_dir)[("BOLT-M8", "A-01")] == 340


def test_move_same_location(ctx):
    with pytest.raises(ValidationError, match="same location"):
        ctx.transfer_service.move("BOLT-M8", "A-01", "a-01", 1)


def test_unknown_location(ctx):
    with pytest.raises(NotFoundError, match="no location 'Z-99'"):
        ctx.stock_service.receive("BOLT-M8", "Z-99", 1)


def test_bad_quantity(cli):
    code, _, err = cli("stock", "receive", "BOLT-M8", "A-01", "0")
    assert code == 1
    assert err == "error: quantity must be a positive whole number, not '0'\n"


def test_locations(cli, data_dir):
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


def test_reserve_and_release(cli, data_dir):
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


def test_delete_item_with_reservation_is_refused(ctx):
    ctx.stock_service.issue("GLOVE-L", "A-02", 8)
    with pytest.raises(StockError, match="item GLOVE-L has open reservations"):
        ctx.item_service.delete("GLOVE-L")


def test_export_stock(cli):
    code, out, _ = cli("export", "stock")
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "sku,name,location,quantity,unit_cost,value"
    assert lines[1] == "BOLT-M8,Hex bolt M8x40,A-01,340,0.12,40.80"
    assert len(lines) == 10
