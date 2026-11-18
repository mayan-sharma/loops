import datetime as dt

import pytest

from shelfmate.errors import ValidationError
from shelfmate.formatters.money import format_money
from shelfmate.formatters.table import render_table
from shelfmate.utils.config import resolve_data_dir, resolve_today
from shelfmate.utils.dates import parse_date
from shelfmate.utils.isbn import is_valid_isbn, normalize_isbn
from shelfmate.utils.text import truncate


def test_isbn():
    assert normalize_isbn("978-0-306-40615-7") == "9780306406157"
    assert is_valid_isbn("0-306-40615-2")
    assert not is_valid_isbn("9780306406158")
    with pytest.raises(ValidationError, match="invalid ISBN 'abc'"):
        normalize_isbn("abc")


def test_money():
    assert format_money(0) == "€0.00"
    assert format_money(125) == "€1.25"
    assert format_money(123456) == "€1,234.56"
    assert format_money(-50) == "-€0.50"


def test_truncate():
    assert truncate("Winter Orchard", 30) == "Winter Orchard"
    assert truncate("The Unlikely Cartography of Small Islands", 30) == "The Unlikely Cartography of..."


def test_table():
    assert render_table(["A", "Num"], [["x", "1"], ["long", "22"]], align="lr") == [
        "A     Num",
        "----  ---",
        "x       1",
        "long   22",
    ]


def test_dates_and_config(tmp_path):
    assert parse_date("2024-02-29") == dt.date(2024, 2, 29)
    with pytest.raises(ValidationError):
        parse_date("29.02.2024")
    assert resolve_data_dir(None, {"SHELFMATE_DATA_DIR": str(tmp_path)}) == tmp_path
    assert resolve_data_dir("x", {"SHELFMATE_DATA_DIR": str(tmp_path)}).name == "x"
    assert resolve_today(None, {"SHELFMATE_TODAY": "2024-01-02"}) == dt.date(2024, 1, 2)
