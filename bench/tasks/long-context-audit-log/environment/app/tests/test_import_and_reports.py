from conftest import NOW, read_records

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


def test_import_items(cli, data_dir, tmp_path):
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


def test_import_missing_column(cli, tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("sku,name\nX-1,Thing\n", encoding="utf-8")
    code, out, err = cli("import", "items", str(path))
    assert code == 1
    assert out == ""
    assert err == "error: bad.csv: missing column(s): category, unit, unit_cost, reorder_level\n"


def test_low_stock_report(cli):
    code, out, _ = cli("report", "low-stock")
    assert code == 0
    assert [line.split()[0] for line in out.splitlines()[2:]] == ["NUT-M8", "GLOVE-L"]


def test_valuation_report(cli):
    code, out, _ = cli("report", "valuation")
    assert code == 0
    lines = out.splitlines()
    assert lines[2] == "A-01             590        $50.80"
    assert lines[-1] == "Total           1223       $946.70"


def test_unknown_now_is_rejected(data_dir, capsys):
    from stockroom.cli.main import main

    code = main(["--data-dir", str(data_dir), "item", "list"], {"STOCKROOM_NOW": "yesterday"})
    assert code == 1
    assert "invalid timestamp 'yesterday'" in capsys.readouterr().err


def test_actor_must_be_one_word(cli):
    code, _, err = cli("--actor", "two words", "item", "list")
    assert code == 1
    assert err == "error: invalid actor 'two words' (one word, at most 40 characters)\n"
