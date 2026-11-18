import datetime as dt
import json

import pytest

from stockroom.cli.main import main
from stockroom.clock import UTC, FixedClock
from stockroom.config import load_settings
from stockroom.context import AppContext

TS = "2024-05-06T14:30:00Z"
KEYS = ["seq", "ts", "actor", "action", "entity", "id", "before", "after"]

TAPE_BEFORE = {"sku": "TAPE-50", "name": "Packing tape 50mm", "category": "packing", "unit": "ea",
               "unit_cost": 2.35, "reorder_level": 24, "created_at": "2024-03-01T08:00:00Z",
               "updated_at": "2024-03-01T08:00:00Z"}
LABEL = {"sku": "LABEL-R", "name": "Thermal labels 100x150", "category": None, "unit": "pack",
         "unit_cost": 12.4, "reorder_level": 5, "created_at": "2024-04-18T11:20:00Z",
         "updated_at": "2024-04-18T11:20:00Z"}


def entry(seq, action, entity, id, before, after, actor="maria", ts=TS):
    return {"seq": seq, "ts": ts, "actor": actor, "action": action, "entity": entity, "id": id,
            "before": before, "after": after}


def level(sku, location, quantity):
    return {"sku": sku, "location": location, "quantity": quantity}


def ok(cli, *args, actor="maria", **kwargs):
    code, out, err = cli(*args, actor=actor, **kwargs)
    assert code == 0, err
    return out


# --- items


def test_hidden_item_create_line_is_exact(cli, audit_path):
    ok(cli, "item", "add", "cable-2m", "USB-C cable 2m", "--cost", "3.9", "--category",
       "Electronics", "--reorder-level", "15")
    assert audit_path.read_text(encoding="utf-8") == (
        '{"seq": 1, "ts": "2024-05-06T14:30:00Z", "actor": "maria", "action": "item.create", '
        '"entity": "item", "id": "CABLE-2M", "before": null, "after": {"sku": "CABLE-2M", '
        '"name": "USB-C cable 2m", "category": "electronics", "unit": "ea", "unit_cost": 3.9, '
        '"reorder_level": 15, "created_at": "2024-05-06T14:30:00Z", '
        '"updated_at": "2024-05-06T14:30:00Z"}}\n'
    )


def test_hidden_entry_key_order(cli, audit_path):
    ok(cli, "item", "add", "PEN-B", "Ballpoint pen", "--cost", "1", "--unit", "box")
    ok(cli, "stock", "receive", "PEN-B", "A-02", "4")
    lines = audit_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    for line in lines:
        assert list(json.loads(line)) == KEYS
    first = json.loads(lines[0])
    assert list(first["after"]) == ["sku", "name", "category", "unit", "unit_cost",
                                    "reorder_level", "created_at", "updated_at"]
    assert first["after"]["unit_cost"] == 1.0
    assert '"unit_cost": 1.0,' in lines[0]
    assert list(json.loads(lines[1])["after"]) == ["sku", "location", "quantity"]


def test_hidden_item_update(cli, audit):
    out = ok(cli, "item", "update", "TAPE-50", "--cost", "2.49")
    assert out == "updated item TAPE-50\n"
    after = dict(TAPE_BEFORE, unit_cost=2.49, updated_at=TS)
    assert audit() == [entry(1, "item.update", "item", "TAPE-50", TAPE_BEFORE, after)]


def test_hidden_item_update_without_changes_logs_nothing(cli, audit):
    ok(cli, "item", "update", "TAPE-50", "--reorder-level", "30")
    assert ok(cli, "item", "update", "TAPE-50", "--reorder-level", "30") == \
        "no changes to item TAPE-50\n"
    assert [e["seq"] for e in audit()] == [1]


def test_hidden_item_update_clearing_category(ctx, audit):
    ctx.item_service.update("BOLT-M8", category="")
    [only] = audit()
    assert only["action"] == "item.update"
    assert only["actor"] == "tester"
    assert only["before"]["category"] == "fasteners"
    assert only["after"]["category"] is None


def test_hidden_item_delete_after_issuing_everything(cli, audit):
    assert ok(cli, "stock", "issue", "LABEL-R", "DOCK-1", "12") == \
        "issued 12 LABEL-R from DOCK-1 (now 0)\n"
    ok(cli, "item", "delete", "LABEL-R")
    assert audit() == [
        entry(1, "stock.issue", "stock", "LABEL-R@DOCK-1", level("LABEL-R", "DOCK-1", 12),
              level("LABEL-R", "DOCK-1", 0)),
        entry(2, "item.delete", "item", "LABEL-R", LABEL, None),
    ]


# --- locations


def test_hidden_location_lifecycle(cli, audit):
    ok(cli, "location", "add", "c-01", "Cage 1", "--kind", "bin", "--capacity", "50")
    ok(cli, "location", "update", "C-01", "--name", "Cage one")
    ok(cli, "location", "update", "C-01", "--no-capacity")
    ok(cli, "location", "update", "C-01", "--no-capacity")  # no change
    ok(cli, "location", "delete", "C-01")
    cage = {"code": "C-01", "name": "Cage 1", "kind": "bin", "capacity": 50}
    renamed = dict(cage, name="Cage one")
    unlimited = dict(renamed, capacity=None)
    assert audit() == [
        entry(1, "location.create", "location", "C-01", None, cage),
        entry(2, "location.update", "location", "C-01", cage, renamed),
        entry(3, "location.update", "location", "C-01", renamed, unlimited),
        entry(4, "location.delete", "location", "C-01", unlimited, None),
    ]


def test_hidden_location_default_kind(cli, audit):
    ok(cli, "location", "add", "S-09", "Shelf 9")
    assert audit()[0]["after"] == {"code": "S-09", "name": "Shelf 9", "kind": "shelf",
                                   "capacity": None}


# --- stock


def test_hidden_receive_existing_row(cli, audit):
    ok(cli, "stock", "receive", "NUT-M8", "A-01", "150")
    assert audit() == [entry(1, "stock.receive", "stock", "NUT-M8@A-01",
                             level("NUT-M8", "A-01", 250), level("NUT-M8", "A-01", 400))]


def test_hidden_receive_first_stock_at_location(cli, audit):
    ok(cli, "stock", "receive", "glove-l", "dock-1", "5")
    assert audit() == [entry(1, "stock.receive", "stock", "GLOVE-L@DOCK-1",
                             level("GLOVE-L", "DOCK-1", 0), level("GLOVE-L", "DOCK-1", 5))]


def test_hidden_issue(cli, audit):
    ok(cli, "stock", "issue", "BOLT-M8", "B-01", "25")
    assert audit() == [entry(1, "stock.issue", "stock", "BOLT-M8@B-01",
                             level("BOLT-M8", "B-01", 60), level("BOLT-M8", "B-01", 35))]


def test_hidden_count(cli, audit):
    ok(cli, "stock", "count", "TAPE-50", "A-02", "27")
    ok(cli, "stock", "count", "TAPE-50", "A-02", "27")  # matches the books now
    ok(cli, "stock", "count", "DRILL-18V", "A-02", "0")
    assert audit() == [
        entry(1, "stock.count", "stock", "TAPE-50@A-02", level("TAPE-50", "A-02", 30),
              level("TAPE-50", "A-02", 27)),
        entry(2, "stock.count", "stock", "DRILL-18V@A-02", level("DRILL-18V", "A-02", 3),
              level("DRILL-18V", "A-02", 0)),
    ]


def test_hidden_count_new_row(cli, audit):
    ok(cli, "stock", "count", "WASHER-M8", "A-01", "40")
    assert audit()[0]["before"] == level("WASHER-M8", "A-01", 0)
    assert audit()[0]["after"] == level("WASHER-M8", "A-01", 40)


def test_hidden_move_writes_out_then_in(cli, audit):
    ok(cli, "--actor", "ken", "stock", "move", "BOLT-M8", "A-01", "B-01", "15")
    assert audit() == [
        entry(1, "stock.move_out", "stock", "BOLT-M8@A-01", level("BOLT-M8", "A-01", 340),
              level("BOLT-M8", "A-01", 325), actor="ken"),
        entry(2, "stock.move_in", "stock", "BOLT-M8@B-01", level("BOLT-M8", "B-01", 60),
              level("BOLT-M8", "B-01", 75), actor="ken"),
    ]


def test_hidden_move_everything_to_new_location(ctx, audit):
    ctx.transfer_service.move("drill-18v", "a-02", "dock-1", 3)
    assert audit() == [
        entry(1, "stock.move_out", "stock", "DRILL-18V@A-02", level("DRILL-18V", "A-02", 3),
              level("DRILL-18V", "A-02", 0), actor="tester"),
        entry(2, "stock.move_in", "stock", "DRILL-18V@DOCK-1", level("DRILL-18V", "DOCK-1", 0),
              level("DRILL-18V", "DOCK-1", 3), actor="tester"),
    ]


# --- reservations


def test_hidden_reservations(cli, audit):
    ok(cli, "reservation", "add", "so-1050", "BOLT-M8", "20")
    ok(cli, "reservation", "release", "1")
    assert audit() == [
        entry(1, "reservation.create", "reservation", "3", None,
              {"id": 3, "order": "SO-1050", "sku": "BOLT-M8", "quantity": 20, "created_at": TS}),
        entry(2, "reservation.release", "reservation", "1",
              {"id": 1, "order": "SO-1040", "sku": "BOLT-M8", "quantity": 100,
               "created_at": "2024-05-02T10:00:00Z"}, None),
    ]


# --- imports

PRICELIST = (
    "sku,name,category,unit,unit_cost,reorder_level\n"
    "TAPE-50,Packing tape 50mm,packing,ea,2.35,24\n"          # unchanged
    "BOX-S,Shipping box small,packing,ea,0.79,120\n"          # updated
    "BOX-M,Shipping box medium,packing,ea,1.15,80\n"          # created
    "BAD SKU,Broken,packing,ea,1,1\n"                         # rejected
    "\n"
    "BOX-M,Shipping box medium again,packing,ea,1.20,80\n"    # duplicate, rejected
    "CLIP-25,Binder clip 25mm,,box,4,\n"                      # created
)


def test_hidden_import_entries(cli, audit, tmp_path):
    path = tmp_path / "in" / "pricelist.csv"
    path.parent.mkdir()
    path.write_text(PRICELIST, encoding="utf-8")
    out = ok(cli, "import", "items", str(path))
    assert out.splitlines()[-1] == "imported pricelist.csv: 2 created, 1 updated, 1 unchanged, 2 rejected"
    box_s = {"sku": "BOX-S", "name": "Shipping box small", "category": "packing", "unit": "ea",
             "unit_cost": 0.85, "reorder_level": 100, "created_at": "2024-03-04T10:15:00Z",
             "updated_at": "2024-03-04T10:15:00Z"}
    assert audit() == [
        entry(1, "item.update", "item", "BOX-S", box_s,
              dict(box_s, unit_cost=0.79, reorder_level=120, updated_at=TS)),
        entry(2, "item.create", "item", "BOX-M", None,
              {"sku": "BOX-M", "name": "Shipping box medium", "category": "packing", "unit": "ea",
               "unit_cost": 1.15, "reorder_level": 80, "created_at": TS, "updated_at": TS}),
        entry(3, "item.create", "item", "CLIP-25", None,
              {"sku": "CLIP-25", "name": "Binder clip 25mm", "category": None, "unit": "box",
               "unit_cost": 4.0, "reorder_level": 0, "created_at": TS, "updated_at": TS}),
        entry(4, "import.items", "import", "pricelist.csv", None,
              {"file": "pricelist.csv", "created": 2, "updated": 1, "unchanged": 1, "rejected": 2}),
    ]
    assert list(audit()[3]["after"]) == ["file", "created", "updated", "unchanged", "rejected"]


def test_hidden_import_without_changes_logs_nothing(cli, audit, tmp_path):
    ok(cli, "location", "add", "C-01", "Cage 1")
    path = tmp_path / "same.csv"
    path.write_text(
        "sku,name,category,unit,unit_cost,reorder_level\n"
        "TAPE-50,Packing tape 50mm,packing,ea,2.35,24\n"
        "NOPE,,packing,ea,1,1\n",
        encoding="utf-8",
    )
    out = ok(cli, "import", "items", str(path))
    assert out.splitlines()[-1] == "imported same.csv: 0 created, 0 updated, 1 unchanged, 1 rejected"
    assert [e["action"] for e in audit()] == ["location.create"]


def test_hidden_import_via_service(ctx, audit, tmp_path):
    path = tmp_path / "one.csv"
    path.write_text("sku,name,category,unit,unit_cost,reorder_level\nWIRE-1,Wire 1mm,,m,0.5,10\n",
                    encoding="utf-8")
    ctx.import_service.import_items(path)
    assert [(e["action"], e["id"], e["actor"]) for e in audit()] == [
        ("item.create", "WIRE-1", "tester"),
        ("import.items", "one.csv", "tester"),
    ]
    assert audit()[1]["after"] == {"file": "one.csv", "created": 1, "updated": 0, "unchanged": 0,
                                   "rejected": 0}


# --- seq, file, clock, actor


def test_hidden_seq_continues_existing_log(cli, audit_path, audit):
    old = (
        '{"seq": 41, "ts": "2024-05-01T08:00:00Z", "actor": "ken", "action": "item.create", '
        '"entity": "item", "id": "X-1", "before": null, "after": {}}\n'
        '{"seq": 42, "ts": "2024-05-01T08:05:00Z", "actor": "ken", "action": "item.delete", '
        '"entity": "item", "id": "X-1", "before": {}, "after": null}\n'
        "\n"
    )
    audit_path.write_text(old, encoding="utf-8")
    ok(cli, "stock", "receive", "NUT-M8", "A-01", "1")
    ok(cli, "stock", "move", "NUT-M8", "A-01", "B-01", "1")
    text = audit_path.read_text(encoding="utf-8")
    assert text.startswith(old.rstrip("\n"))
    assert [e["seq"] for e in audit()] == [41, 42, 43, 44, 45]


def test_hidden_empty_log_starts_at_one(cli, audit_path, audit):
    audit_path.write_text("", encoding="utf-8")
    ok(cli, "item", "add", "PEN-B", "Ballpoint pen", "--cost", "0.3")
    ok(cli, "item", "add", "PEN-R", "Red pen", "--cost", "0.3")
    assert [e["seq"] for e in audit()] == [1, 2]


def test_hidden_audit_path_from_config(make_data_dir, capsys):
    data_dir = make_data_dir(audit_log="logs/trail.jsonl")
    code = main(["--data-dir", str(data_dir), "location", "add", "C-01", "Cage"],
                {"STOCKROOM_NOW": TS})
    assert code == 0
    assert not (data_dir / "audit.jsonl").exists()
    lines = (data_dir / "logs" / "trail.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["action"] for line in lines] == ["location.create"]


def test_hidden_default_audit_path_without_config(make_data_dir, capsys):
    data_dir = make_data_dir(config=None)
    assert main(["--data-dir", str(data_dir), "stock", "issue", "NUT-M8", "A-01", "10"],
                {"STOCKROOM_NOW": TS}) == 0
    [line] = (data_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["action"] == "stock.issue"


def test_hidden_audit_disabled(make_data_dir, capsys):
    data_dir = make_data_dir(audit_log=None)
    assert main(["--data-dir", str(data_dir), "location", "add", "C-01", "Cage"],
                {"STOCKROOM_NOW": TS}) == 0
    assert sorted(p.name for p in data_dir.iterdir()) == [
        "items.json", "locations.json", "reservations.json", "stock.json", "stockroom.json"]


def test_hidden_clock_and_default_actor(cli, audit):
    code, _, err = cli("item", "add", "PEN-B", "Ballpoint pen", "--cost", "0.3",
                       now="2024-11-02T01:15:09+02:00")
    assert code == 0, err
    [only] = audit()
    assert only["ts"] == "2024-11-01T23:15:09Z"
    assert only["actor"] == "system"
    assert only["after"]["created_at"] == "2024-11-01T23:15:09Z"


def test_hidden_actor_flag_beats_env(cli, audit):
    ok(cli, "--actor", "ken", "item", "add", "PEN-B", "Ballpoint pen", "--cost", "0.3",
       actor="maria")
    ok(cli, "item", "add", "PEN-R", "Red pen", "--cost", "0.3", actor="maria")
    assert [e["actor"] for e in audit()] == ["ken", "maria"]


def test_hidden_service_context(data_dir, audit):
    moment = dt.datetime(2024, 6, 1, 7, 0, 5, tzinfo=UTC)
    ctx = AppContext(load_settings(data_dir), clock=FixedClock(moment), actor="ana")
    ctx.location_service.create("Q-1", "Quarantine", kind="pallet", capacity=10)
    ctx.stock_service.receive("BOX-S", "Q-1", 10)
    assert [(e["seq"], e["ts"], e["actor"], e["action"]) for e in audit()] == [
        (1, "2024-06-01T07:00:05Z", "ana", "location.create"),
        (2, "2024-06-01T07:00:05Z", "ana", "stock.receive"),
    ]


def test_hidden_non_ascii_written_as_is(cli, audit_path):
    ok(cli, "item", "add", "SCHR-8", "Schraube M8 verzinkt, Müller", "--cost", "0.2")
    text = audit_path.read_text(encoding="utf-8")
    assert '"name": "Schraube M8 verzinkt, Müller"' in text
    assert "\\u00fc" not in text


# --- nothing for failures or read-only commands

FAILING = [
    ["item", "add", "BOLT-M8", "Another bolt", "--cost", "0.2"],
    ["item", "add", "X-1", "Thing", "--cost", "-1"],
    ["item", "update", "NOPE-1", "--cost", "1"],
    ["item", "delete", "BOLT-M8"],
    ["location", "add", "A-01", "Again"],
    ["location", "update", "B-01", "--capacity", "100"],
    ["location", "delete", "A-02"],
    ["stock", "receive", "WASHER-M8", "B-01", "21"],
    ["stock", "receive", "BOLT-M8", "Z-99", "1"],
    ["stock", "issue", "DRILL-18V", "A-02", "4"],
    ["stock", "count", "TAPE-50", "B-01", "500"],
    ["stock", "move", "BOLT-M8", "A-01", "B-01", "30"],
    ["stock", "move", "BOLT-M8", "A-01", "A-01", "1"],
    ["stock", "move", "BOLT-M8", "A-01", "B-01", "341"],
    ["reservation", "add", "SO-1051", "BOLT-M8", "301"],
    ["reservation", "release", "9"],
]


@pytest.mark.parametrize("args", FAILING,
                         ids=[f"{i:02d}-{a[0]}-{a[1]}" for i, a in enumerate(FAILING)])
def test_hidden_failed_operation_logs_nothing(cli, audit, records, args):
    ok(cli, "location", "add", "C-01", "Cage 1")
    before = {name: records(name, key) for name, key in
              (("items.json", "items"), ("locations.json", "locations"),
               ("stock.json", "stock"), ("reservations.json", "reservations"))}
    code, out, err = cli(*args, actor="maria")
    assert code == 1
    assert out == ""
    assert err.startswith("error: ")
    assert [e["action"] for e in audit()] == ["location.create"]
    assert {name: records(name, key) for name, key in
            (("items.json", "items"), ("locations.json", "locations"),
             ("stock.json", "stock"), ("reservations.json", "reservations"))} == before


def test_hidden_failed_import_logs_nothing(cli, audit, tmp_path):
    ok(cli, "location", "add", "C-01", "Cage 1")
    path = tmp_path / "bad.csv"
    path.write_text("sku,name\nX-1,Thing\n", encoding="utf-8")
    code, _, _ = cli("import", "items", str(path))
    assert code == 1
    assert len(audit()) == 1


READ_ONLY = [
    ["item", "list"],
    ["item", "show", "BOLT-M8"],
    ["location", "list"],
    ["stock", "show"],
    ["reservation", "list"],
    ["report", "low-stock"],
    ["report", "valuation"],
    ["report", "totals"],
    ["export", "stock"],
]


def test_hidden_read_only_commands_log_nothing(cli, audit):
    ok(cli, "stock", "receive", "NUT-M8", "A-01", "1")
    for args in READ_ONLY:
        ok(cli, *args)
    assert len(audit()) == 1


def test_hidden_mixed_session(cli, audit):
    ok(cli, "item", "add", "PEN-B", "Ballpoint pen", "--cost", "0.3", "--unit", "box")
    ok(cli, "location", "add", "C-01", "Cage 1", "--capacity", "20")
    ok(cli, "stock", "receive", "PEN-B", "C-01", "12")
    cli("stock", "receive", "PEN-B", "C-01", "9", actor="maria")  # full: fails
    ok(cli, "stock", "move", "PEN-B", "C-01", "A-02", "12", actor="ken")
    ok(cli, "location", "delete", "C-01")
    ok(cli, "stock", "issue", "PEN-B", "A-02", "12")
    ok(cli, "item", "delete", "PEN-B")
    assert [(e["seq"], e["action"], e["id"], e["actor"]) for e in audit()] == [
        (1, "item.create", "PEN-B", "maria"),
        (2, "location.create", "C-01", "maria"),
        (3, "stock.receive", "PEN-B@C-01", "maria"),
        (4, "stock.move_out", "PEN-B@C-01", "ken"),
        (5, "stock.move_in", "PEN-B@A-02", "ken"),
        (6, "location.delete", "C-01", "maria"),
        (7, "stock.issue", "PEN-B@A-02", "maria"),
        (8, "item.delete", "PEN-B", "maria"),
    ]
