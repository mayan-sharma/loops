"""The repository's existing tests (behaviour that must not change)."""

import csv
import datetime as dt
import json

import pytest

from shelfmate.cli.context import AppContext
from shelfmate.cli.main import main
from shelfmate.errors import LoanError, NotFoundError, ValidationError
from shelfmate.formatters.money import format_money
from shelfmate.formatters.table import render_table
from shelfmate.services.fines import late_fee_cents
from shelfmate.utils.config import Settings, resolve_data_dir, resolve_today
from shelfmate.utils.dates import parse_date
from shelfmate.utils.isbn import is_valid_isbn, normalize_isbn
from shelfmate.utils.text import truncate

TODAY = "2024-05-20"

BOOKS = [
    {"isbn": "9780306406157", "title": "The Lantern Keeper's Almanac", "author": "Iris Vandermeer",
     "copies": 2},
    {"isbn": "9781843560289", "title": "Salt Roads of the North", "author": "Tomas Okafor",
     "copies": 1},
    {"isbn": "9780061120084", "title": "A Field Guide to Quiet Machines", "author": "Priya Raman",
     "copies": 3},
    {"isbn": "9781593275990", "title": "Notes from the Floodplain", "author": "Hugo Brandt",
     "copies": 1},
    {"isbn": "9780767908184", "title": "Winter Orchard", "author": "Mei Lindqvist", "copies": 2},
    {"isbn": "9781450284578", "title": "The Unlikely Cartography of Small Islands",
     "author": "Ada Fernhill", "copies": 1},
]

MEMBERS = [
    {"id": 1, "name": "Jonas Weber", "email": "jonas@example.org"},
    {"id": 2, "name": "Amara Nwosu"},
    {"id": 3, "name": "Lena Fischer", "email": "lena@example.org"},
    {"id": 4, "name": "Ravi Kapoor"},
]

LOANS = [
    {"id": 1, "isbn": "9780306406157", "member_id": 1, "lent_on": "2024-05-01", "due": "2024-05-15",
     "renewals": 0},
    {"id": 2, "isbn": "9780061120084", "member_id": 1, "lent_on": "2024-05-10", "due": "2024-05-24",
     "renewals": 0},
    {"id": 3, "isbn": "9781843560289", "member_id": 2, "lent_on": "2024-04-20", "due": "2024-05-04",
     "renewals": 0, "returned_on": "2024-05-08", "fine_cents": 100},
    {"id": 4, "isbn": "9780061120084", "member_id": 3, "lent_on": "2024-04-14", "due": "2024-05-26",
     "renewals": 2},
    {"id": 5, "isbn": "9781450284578", "member_id": 3, "lent_on": "2024-04-25", "due": "2024-05-09",
     "renewals": 0, "returned_on": "2024-05-09", "fine_cents": 0},
    {"id": 6, "isbn": "9781593275990", "member_id": 2, "lent_on": "2024-05-02", "due": "2024-05-16",
     "renewals": 0},
    {"id": 7, "isbn": "9780767908184", "member_id": 4, "lent_on": "2024-03-01", "due": "2024-03-15",
     "renewals": 0, "returned_on": "2024-03-29", "fine_cents": 350},
]


def write_data(directory, books=BOOKS, members=MEMBERS, loans=LOANS):
    directory.mkdir(parents=True, exist_ok=True)
    for name, key, records in (("books.json", "books", books), ("members.json", "members", members),
                               ("loans.json", "loans", loans)):
        (directory / name).write_text(json.dumps({key: records}, indent=2), encoding="utf-8")
    return directory


@pytest.fixture
def data_dir(tmp_path):
    return write_data(tmp_path / "data")


@pytest.fixture
def cli(data_dir, capsys):
    """Run the CLI on ``data_dir`` with today = 2024-05-20; returns (status, stdout, stderr)."""

    def run(*args, environ=None):
        code = main(["--data-dir", str(data_dir), "--today", TODAY, *args], environ or {})
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


# --- from tests/test_cli.py

def test_hidden_books_listing(cli):
    code, out, err = cli("books")
    assert code == 0, err
    assert out == (
        "ISBN           Title                           Author           Available\n"
        "-------------  ------------------------------  ---------------  ---------\n"
        "9780061120084  A Field Guide to Quiet Mach...  Priya Raman            1/3\n"
        "9781593275990  Notes from the Floodplain       Hugo Brandt            0/1\n"
        "9781843560289  Salt Roads of the North         Tomas Okafor           1/1\n"
        "9780306406157  The Lantern Keeper's Almanac    Iris Vandermeer        1/2\n"
        "9781450284578  The Unlikely Cartography of...  Ada Fernhill           1/1\n"
        "9780767908184  Winter Orchard                  Mei Lindqvist          2/2\n"
    )


def test_hidden_books_available_only(cli):
    _, out, _ = cli("books", "--available")
    assert "Notes from the Floodplain" not in out
    assert len(out.splitlines()) == 7


def test_hidden_books_empty(tmp_path, capsys):
    from shelfmate.cli.main import main

    directory = write_data(tmp_path / "empty", books=[], members=[], loans=[])
    assert main(["--data-dir", str(directory), "books"], {}) == 0
    assert capsys.readouterr().out == "No books found.\n"


def test_hidden_members_listing(cli):
    code, out, _ = cli("members")
    assert code == 0
    assert out == (
        "ID  Name          Email              Active loans\n"
        "--  ------------  -----------------  ------------\n"
        " 1  Jonas Weber   jonas@example.org             2\n"
        " 2  Amara Nwosu   -                             1\n"
        " 3  Lena Fischer  lena@example.org              1\n"
        " 4  Ravi Kapoor   -                             0\n"
    )


def test_hidden_loans_listing(cli):
    code, out, _ = cli("loans")
    assert code == 0
    assert out == (
        "Title                           Member        Due\n"
        "------------------------------  ------------  ----------\n"
        "The Lantern Keeper's Almanac    Jonas Weber   2024-05-15\n"
        "Notes from the Floodplain       Amara Nwosu   2024-05-16\n"
        "A Field Guide to Quiet Mach...  Jonas Weber   2024-05-24\n"
        "A Field Guide to Quiet Mach...  Lena Fischer  2024-05-26\n"
        "\n"
        "4 active loans\n"
    )


def test_hidden_loans_for_one_member(cli):
    _, out, _ = cli("loans", "--member", "2")
    assert out.splitlines()[-1] == "1 active loan"
    _, out, _ = cli("loans", "--member", "4")
    assert out == "No active loans.\n"


def test_hidden_overdue(cli):
    _, out, _ = cli("overdue")
    assert out == (
        "Title                         Member       Due         Days overdue\n"
        "----------------------------  -----------  ----------  ------------\n"
        "The Lantern Keeper's Almanac  Jonas Weber  2024-05-15             5\n"
        "Notes from the Floodplain     Amara Nwosu  2024-05-16             4\n"
    )


def test_hidden_stats(cli):
    _, out, _ = cli("stats")
    assert out == (
        "Books: 6 (10 copies)\n"
        "Members: 4\n"
        "Active loans: 4 (2 overdue)\n"
        "Fines collected: €4.50\n"
    )


def test_hidden_lend_return_renew(cli):
    assert cli("lend", "9780767908184", "4") == (
        0, "Lent 'Winter Orchard' to Ravi Kapoor, due 2024-06-03.\n", "")
    assert cli("renew", "9780767908184", "4") == (
        0, "Renewed 'Winter Orchard' until 2024-06-17.\n", "")
    assert cli("return", "9780767908184", "4") == (0, "Returned 'Winter Orchard'.\n", "")


def test_hidden_late_return_charges_fine(cli, data_dir):
    code, out, _ = cli("return", "9780306406157", "1")
    assert (code, out) == (0, "Returned 'The Lantern Keeper's Almanac' late. Fine: €1.25\n")
    loans = json.loads((data_dir / "loans.json").read_text(encoding="utf-8"))["loans"]
    assert loans[0]["returned_on"] == "2024-05-20" and loans[0]["fine_cents"] == 125


def test_hidden_add_book_and_member(cli):
    assert cli("add-book", "978-1-86197-271-2", "Paper Lanterns", "--author", "Ruth Achebe") == (
        0, "Added book 9781861972712: Paper Lanterns\n", "")
    assert cli("add-member", "Sofia Brandt", "--email", "sofia@example.org") == (
        0, "Registered member #5: Sofia Brandt\n", "")


def test_hidden_errors(cli):
    assert cli("lend", "9781861972712", "1") == (1, "", "error: no book with ISBN 9781861972712\n")
    assert cli("lend", "9780767908184", "9") == (1, "", "error: no member #9\n")
    assert cli("lend", "9781593275990", "4") == (
        1, "", "error: no copies of 'Notes from the Floodplain' are available\n")
    assert cli("add-book", "12345", "X", "--author", "Y") == (1, "", "error: invalid ISBN '12345'\n")
    assert cli("renew", "9780061120084", "3") == (
        1, "", "error: 'A Field Guide to Quiet Machines' has already been renewed 2 times\n")


def test_hidden_export_writes_every_loan(cli, tmp_path):
    target = tmp_path / "loans.csv"
    code, out, _ = cli("export", str(target))
    assert (code, out) == (0, f"Exported 7 loans to {target}\n")
    with target.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["loan_id"] for row in rows] == [str(i) for i in range(1, 8)]
    assert rows[2]["returned_on"] == "2024-05-08" and rows[2]["fine_cents"] == "100"


def test_hidden_import_books(cli, tmp_path):
    source = tmp_path / "donations.csv"
    source.write_text(
        "isbn,title,author,copies\n"
        "978-1-86197-271-2,Paper Lanterns,Ruth Achebe,2\n"
        f"{BOOKS[0]['isbn']},Duplicate,Someone,1\n"
        "123,Broken,Nobody,\n",
        encoding="utf-8",
    )
    code, out, _ = cli("import-books", str(source))
    assert code == 0
    assert out.splitlines() == [
        "line 4: invalid ISBN '123'",
        "line 3: a book with ISBN 9780306406157 already exists",
        "import-books: 1 added, 2 skipped",
    ]


def test_hidden_check_clean_data(cli):
    assert cli("check") == (0, "check: no problems found\n", "")


def test_hidden_usage_error_exit_status(cli):
    code, out, _ = cli("lend", "9780767908184")
    assert code == 2 and out == ""


# --- from tests/test_services.py

TODAY_DATE = dt.date(2024, 5, 20)


@pytest.fixture
def ctx(data_dir):
    return AppContext(data_dir, TODAY_DATE)


def test_hidden_lend_respects_member_limit(ctx):
    ctx.loans.lend("9780767908184", 1)
    with pytest.raises(LoanError, match="Jonas Weber already has 3 books on loan"):
        ctx.loans.lend("9781843560289", 1)


def test_hidden_lend_rejects_out_of_range_period(ctx):
    with pytest.raises(ValidationError, match="between 1 and 60 days"):
        ctx.loans.lend("9780767908184", 4, days=61)


def test_hidden_return_requires_active_loan(ctx):
    with pytest.raises(LoanError, match="is not on loan to Ravi Kapoor"):
        ctx.loans.return_book("9780767908184", 4)


def test_hidden_unknown_member_and_book(ctx):
    with pytest.raises(NotFoundError, match=r"no member #42"):
        ctx.members.get(42)
    with pytest.raises(NotFoundError, match="no book with ISBN 9780393322781"):
        ctx.catalog.get_book("978-0-393-32278-1")


def test_hidden_duplicate_isbn(ctx):
    with pytest.raises(ValidationError, match="a book with ISBN 9780306406157 already exists"):
        ctx.catalog.add_book("9780306406157", "Again", "Someone")


def test_hidden_overdue_order(ctx):
    assert [e.loan.id for e in ctx.loans.overdue()] == [1, 6]


def test_hidden_stats_service(ctx):
    stats = ctx.reports.stats()
    assert (stats.books, stats.copies, stats.members) == (6, 10, 4)
    assert (stats.active_loans, stats.overdue_loans, stats.fines_cents) == (4, 2, 450)


@pytest.mark.parametrize("returned, fee", [
    (dt.date(2024, 5, 15), 0),
    (dt.date(2024, 5, 16), 25),
    (dt.date(2024, 5, 29), 350),
    (dt.date(2024, 7, 1), 500),
])
def test_hidden_late_fee(returned, fee):
    assert late_fee_cents(dt.date(2024, 5, 15), returned, Settings()) == fee


# --- from tests/test_utils.py

def test_hidden_isbn():
    assert normalize_isbn("978-0-306-40615-7") == "9780306406157"
    assert is_valid_isbn("0-306-40615-2")
    assert not is_valid_isbn("9780306406158")
    with pytest.raises(ValidationError, match="invalid ISBN 'abc'"):
        normalize_isbn("abc")


def test_hidden_money():
    assert format_money(0) == "€0.00"
    assert format_money(125) == "€1.25"
    assert format_money(123456) == "€1,234.56"
    assert format_money(-50) == "-€0.50"


def test_hidden_truncate():
    assert truncate("Winter Orchard", 30) == "Winter Orchard"
    assert truncate("The Unlikely Cartography of Small Islands", 30) == "The Unlikely Cartography of..."


def test_hidden_table():
    assert render_table(["A", "Num"], [["x", "1"], ["long", "22"]], align="lr") == [
        "A     Num",
        "----  ---",
        "x       1",
        "long   22",
    ]


def test_hidden_dates_and_config(tmp_path):
    assert parse_date("2024-02-29") == dt.date(2024, 2, 29)
    with pytest.raises(ValidationError):
        parse_date("29.02.2024")
    assert resolve_data_dir(None, {"SHELFMATE_DATA_DIR": str(tmp_path)}) == tmp_path
    assert resolve_data_dir("x", {"SHELFMATE_DATA_DIR": str(tmp_path)}).name == "x"
    assert resolve_today(None, {"SHELFMATE_TODAY": "2024-01-02"}) == dt.date(2024, 1, 2)
