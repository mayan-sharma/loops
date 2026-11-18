import json
import subprocess
import sys
from pathlib import Path

import pytest

from importer.reader import decode_bytes, read_rows

BOM = b"\xef\xbb\xbf"
HEADER = "customer_id,name,email,city,country\n"


def rec(id_, name, email, city, country, source):
    return {"id": id_, "name": name, "email": email, "city": city, "country": country,
            "source": source}


CRM, SHOP, LYON, GRAZ = ("crm_export_2024-11.csv", "shop_signups.csv",
                         "legacy_branch_lyon.csv", "legacy_branch_graz.csv")
EXPECTED = [
    rec(1001, "José Álvarez", "jose.alvarez@example.com", "Málaga", "ES", CRM),
    rec(1002, "Jürgen Müller", "j.mueller@example.de", "München", "DE", CRM),
    rec(1003, "Søren Kierkegaard", "soren@example.dk", "København", "DK", CRM),
    rec(1004, "Nguyễn Văn An", "an.nguyen@example.vn", "Hà Nội", "VN", CRM),
    rec(1005, "Zoë Dvořák", "zoe.dvorak@example.cz", "Brno", "CZ", CRM),
    rec(1006, "Müller-Lüdenscheidt, Anna", "anna@example.de", "Köln", "DE", CRM),
    rec(1007, "Ana Lúcia Ribeiro", "ana.ribeiro@example.com.br", "São Paulo", "BR", CRM),
    rec(1008, "Tom Baker", "tom.baker@example.co.uk", "London", "GB", CRM),
    rec(1010, "Łukasz Żółć", "lukasz@example.pl", "Łódź", "PL", SHOP),
    rec(1011, "Chloé Dubois", "chloe.dubois@example.fr", "Besançon", "FR", SHOP),
    rec(1012, "Ólafur Arnalds", "olafur@example.is", "Reykjavík", "IS", SHOP),
    rec(1013, "Ayşe Yılmaz", "ayse@example.com.tr", "İstanbul", "TR", SHOP),
    rec(1020, "Benoît Lefèvre", "benoit.lefevre@example.fr", "Lyon", "FR", LYON),
    rec(1021, "Renée O’Connor", "renee@example.ie", "Dún Laoghaire", "IE", LYON),
    rec(1022, "François Œillet", "f.oeillet@example.fr", "Saint-Étienne", "FR", LYON),
    rec(1023, "Paul “Popol” Martin", "paul.martin@example.fr", "Villeurbanne", "FR", LYON),
    rec(1024, "Ætla Þórsdóttir", "aetla@example.is", "Akureyri", "IS", LYON),
    rec(1030, "Käthe Groß", "kaethe@example.at", "Graz", "AT", GRAZ),
    rec(1031, "Ägidius Öhlinger", "aegidius@example.at", "Leoben", "AT", GRAZ),
    rec(1032, "Šárka Novák", "sarka@example.cz", "Graz", "AT", GRAZ),
]


def expected_bytes(records):
    return (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def run_importer(incoming, out):
    return subprocess.run([sys.executable, "-m", "importer", str(incoming), str(out)],
                          cwd=Path.cwd(), capture_output=True, text=True, encoding="utf-8")


# --- the regenerated /app/out/customers.json

@pytest.fixture
def out_bytes():
    path = Path.cwd() / "out" / "customers.json"
    assert path.is_file(), "out/customers.json is missing"
    return path.read_bytes()


def test_hidden_output_is_valid_utf8_json(out_bytes):
    assert not out_bytes.startswith(BOM)
    assert isinstance(json.loads(out_bytes.decode("utf-8")), list)


def test_hidden_output_records(out_bytes):
    assert json.loads(out_bytes.decode("utf-8")) == EXPECTED


def test_hidden_output_has_no_mojibake(out_bytes):
    text = json.dumps(json.loads(out_bytes.decode("utf-8")), ensure_ascii=False)
    for marker in ("Ã", "Â", "Å", "﻿", "�", "ï»¿"):
        assert marker not in text


def test_hidden_output_includes_bom_file_rows(out_bytes):
    ids = [r["id"] for r in json.loads(out_bytes.decode("utf-8"))]
    assert [i for i in ids if 1010 <= i <= 1013] == [1010, 1011, 1012, 1013]


def test_hidden_output_writes_characters_unescaped(out_bytes):
    assert "José Álvarez".encode("utf-8") in out_bytes
    assert b"\\u00" not in out_bytes


def test_hidden_output_exact_bytes(out_bytes):
    assert out_bytes == expected_bytes(EXPECTED)


# --- decode_bytes

@pytest.mark.parametrize("data,text", [
    (b"plain ascii\n", "plain ascii\n"),
    ("José Müller\n".encode("utf-8"), "José Müller\n"),
    (BOM + "José\n".encode("utf-8"), "José\n"),
    (BOM + b"id,name\n", "id,name\n"),
    (BOM, ""),
    (b"", ""),
    ("José Müller\n".encode("cp1252"), "José Müller\n"),
    (b"O\x92Connor \x93hi\x94 \x80 5 \x8a\x9c", "O’Connor “hi” € 5 Šœ"),
    ("Nguyễn Văn An".encode("utf-8"), "Nguyễn Văn An"),
    # Valid UTF-8 wins even though it is also valid Windows-1252.
    (b"Caf\xc3\xa9", "Café"),
    # One invalid sequence anywhere makes the whole input Windows-1252.
    ("Zoë ".encode("utf-8")[:3] + b" Ren\xe9e", "ZoÃ Renée"),
    # A BOM is only a BOM at the very start.
    (b"a" + BOM, "a﻿"),
])
def test_hidden_decode_bytes(data, text):
    assert decode_bytes(data) == text


def test_hidden_read_rows_strips_bom_from_header(tmp_path):
    path = tmp_path / "shop.csv"
    path.write_bytes(BOM + (HEADER + "1,Chloé,c@x.fr,Besançon,FR\n").encode("utf-8"))
    assert read_rows(path) == [
        {"customer_id": "1", "name": "Chloé", "email": "c@x.fr", "city": "Besançon",
         "country": "FR"},
    ]


# --- the importer on other drop zones

def test_hidden_importer_on_mixed_exports(tmp_path):
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    # Excel on Windows: Windows-1252 with CRLF line endings and quoted fields.
    (incoming / "excel.csv").write_bytes(
        (HEADER + '7,"Lefèvre, Benoît",B@X.FR,Orléans,fr\n'
         '8,"Anaïs ""Nana"" Roux",anais@x.fr,Nîmes,FR\n'
         "9,Søren Ågård,soren@x.dk,Århus,DK\n").replace("\n", "\r\n").encode("cp1252"))
    # Web shop: BOM, CRLF.
    (incoming / "shop.csv").write_bytes(
        BOM + (HEADER + "4,Łukasz Wiśniewski,l@x.pl,Gdańsk,PL\n").replace("\n", "\r\n").encode("utf-8"))
    # CRM: UTF-8 whose only non-ASCII character is in the last row.
    (incoming / "crm.csv").write_bytes(
        (HEADER + "1,Ann Lee,ann@x.org,Leeds,GB\n2,Bob Ray,bob@x.org,Hull,GB\n"
         "3,Zoë Smith,zoe@x.org,York,GB\n").encode("utf-8"))
    (incoming / "notes.txt").write_bytes("Notizen über Exporte\n".encode("cp1252"))
    out = tmp_path / "result" / "customers.json"
    proc = run_importer(incoming, out)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "imported 7 customers from 3 files\n"
    assert out.read_bytes() == expected_bytes([
        rec(1, "Ann Lee", "ann@x.org", "Leeds", "GB", "crm.csv"),
        rec(2, "Bob Ray", "bob@x.org", "Hull", "GB", "crm.csv"),
        rec(3, "Zoë Smith", "zoe@x.org", "York", "GB", "crm.csv"),
        rec(4, "Łukasz Wiśniewski", "l@x.pl", "Gdańsk", "PL", "shop.csv"),
        rec(7, "Lefèvre, Benoît", "b@x.fr", "Orléans", "FR", "excel.csv"),
        rec(8, 'Anaïs "Nana" Roux', "anais@x.fr", "Nîmes", "FR", "excel.csv"),
        rec(9, "Søren Ågård", "soren@x.dk", "Århus", "DK", "excel.csv"),
    ])


def test_hidden_importer_cp1252_punctuation(tmp_path):
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / "till.csv").write_bytes(
        (HEADER + "11,Seán O’Brien,sean@x.ie,Cork,IE\n"
         "12,Chloë “Coco” Martin,coco@x.fr,Lille,FR\n").encode("cp1252"))
    out = tmp_path / "customers.json"
    assert run_importer(incoming, out).returncode == 0
    names = [r["name"] for r in json.loads(out.read_bytes().decode("utf-8"))]
    assert names == ["Seán O’Brien", "Chloë “Coco” Martin"]


def test_hidden_importer_ascii_only_still_works(tmp_path):
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / "a.csv").write_bytes((HEADER + "5,Eve,eve@x.org,Ely,GB\n,,,,\n").encode())
    out = tmp_path / "customers.json"
    proc = run_importer(incoming, out)
    assert proc.returncode == 0
    assert proc.stdout == "imported 1 customers from 1 files\n"
    assert out.read_bytes() == expected_bytes([rec(5, "Eve", "eve@x.org", "Ely", "GB", "a.csv")])
