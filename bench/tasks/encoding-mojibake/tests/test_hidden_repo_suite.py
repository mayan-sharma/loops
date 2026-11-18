"""The repository's own tests (tests/test_importer.py), which must keep passing."""

import json

from importer.__main__ import import_dir, main
from importer.normalize import normalize_row
from importer.reader import read_rows

HEADER = "customer_id,name,email,city,country\n"


def test_hidden_normalize_row():
    row = {"customer_id": " 42 ", "name": "  Ada   Lovelace ", "email": " Ada@Example.COM ",
           "city": " London ", "country": "gb"}
    assert normalize_row(row, "a.csv") == {
        "id": 42, "name": "Ada Lovelace", "email": "ada@example.com", "city": "London",
        "country": "GB", "source": "a.csv",
    }


def test_hidden_rows_without_id_are_skipped():
    assert normalize_row({"customer_id": "  ", "name": "x"}, "a.csv") is None


def test_hidden_read_rows_ascii(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes((HEADER + "1,Ada,ada@example.com,London,GB\n\n").encode("ascii"))
    assert read_rows(path) == [
        {"customer_id": "1", "name": "Ada", "email": "ada@example.com", "city": "London",
         "country": "GB"},
    ]


def test_hidden_header_names_are_normalised(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes(b" Customer_ID ,NAME,Email,City,Country\n7,Bob,b@x.org,Leeds,gb\n")
    assert read_rows(path)[0]["customer_id"] == "7"


def test_hidden_import_dir_sorts_by_id_and_ignores_other_files(tmp_path):
    (tmp_path / "b.csv").write_bytes((HEADER + "3,Cy,c@x.org,York,GB\n1,Al,a@x.org,Bath,GB\n").encode())
    (tmp_path / "a.csv").write_bytes((HEADER + "2,Bo,b@x.org,Hull,GB\n").encode())
    (tmp_path / "notes.txt").write_bytes(b"not a csv\n")
    records, nfiles = import_dir(tmp_path)
    assert nfiles == 2
    assert [(r["id"], r["source"]) for r in records] == [(1, "b.csv"), (2, "a.csv"), (3, "b.csv")]


def test_hidden_main_writes_json(tmp_path, capsys):
    incoming = tmp_path / "in"
    incoming.mkdir()
    (incoming / "a.csv").write_bytes((HEADER + "5,Eve,eve@x.org,Ely,GB\n").encode())
    out = tmp_path / "out" / "customers.json"
    assert main([str(incoming), str(out)]) == 0
    assert capsys.readouterr().out == "imported 1 customers from 1 files\n"
    assert json.loads(out.read_text(encoding="utf-8")) == [
        {"id": 5, "name": "Eve", "email": "eve@x.org", "city": "Ely", "country": "GB",
         "source": "a.csv"},
    ]
