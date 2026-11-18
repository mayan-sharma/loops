import csv
import json

from conftest import BOOKS, write_data


def test_books_listing(cli):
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


def test_books_available_only(cli):
    _, out, _ = cli("books", "--available")
    assert "Notes from the Floodplain" not in out
    assert len(out.splitlines()) == 7


def test_books_empty(tmp_path, capsys):
    from shelfmate.cli.main import main

    directory = write_data(tmp_path / "empty", books=[], members=[], loans=[])
    assert main(["--data-dir", str(directory), "books"], {}) == 0
    assert capsys.readouterr().out == "No books found.\n"


def test_members_listing(cli):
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


def test_loans_listing(cli):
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


def test_loans_for_one_member(cli):
    _, out, _ = cli("loans", "--member", "2")
    assert out.splitlines()[-1] == "1 active loan"
    _, out, _ = cli("loans", "--member", "4")
    assert out == "No active loans.\n"


def test_overdue(cli):
    _, out, _ = cli("overdue")
    assert out == (
        "Title                         Member       Due         Days overdue\n"
        "----------------------------  -----------  ----------  ------------\n"
        "The Lantern Keeper's Almanac  Jonas Weber  2024-05-15             5\n"
        "Notes from the Floodplain     Amara Nwosu  2024-05-16             4\n"
    )


def test_stats(cli):
    _, out, _ = cli("stats")
    assert out == (
        "Books: 6 (10 copies)\n"
        "Members: 4\n"
        "Active loans: 4 (2 overdue)\n"
        "Fines collected: €4.50\n"
    )


def test_lend_return_renew(cli):
    assert cli("lend", "9780767908184", "4") == (
        0, "Lent 'Winter Orchard' to Ravi Kapoor, due 2024-06-03.\n", "")
    assert cli("renew", "9780767908184", "4") == (
        0, "Renewed 'Winter Orchard' until 2024-06-17.\n", "")
    assert cli("return", "9780767908184", "4") == (0, "Returned 'Winter Orchard'.\n", "")


def test_late_return_charges_fine(cli, data_dir):
    code, out, _ = cli("return", "9780306406157", "1")
    assert (code, out) == (0, "Returned 'The Lantern Keeper's Almanac' late. Fine: €1.25\n")
    loans = json.loads((data_dir / "loans.json").read_text(encoding="utf-8"))["loans"]
    assert loans[0]["returned_on"] == "2024-05-20" and loans[0]["fine_cents"] == 125


def test_add_book_and_member(cli):
    assert cli("add-book", "978-1-86197-271-2", "Paper Lanterns", "--author", "Ruth Achebe") == (
        0, "Added book 9781861972712: Paper Lanterns\n", "")
    assert cli("add-member", "Sofia Brandt", "--email", "sofia@example.org") == (
        0, "Registered member #5: Sofia Brandt\n", "")


def test_errors(cli):
    assert cli("lend", "9781861972712", "1") == (1, "", "error: no book with ISBN 9781861972712\n")
    assert cli("lend", "9780767908184", "9") == (1, "", "error: no member #9\n")
    assert cli("lend", "9781593275990", "4") == (
        1, "", "error: no copies of 'Notes from the Floodplain' are available\n")
    assert cli("add-book", "12345", "X", "--author", "Y") == (1, "", "error: invalid ISBN '12345'\n")
    assert cli("renew", "9780061120084", "3") == (
        1, "", "error: 'A Field Guide to Quiet Machines' has already been renewed 2 times\n")


def test_export_writes_every_loan(cli, tmp_path):
    target = tmp_path / "loans.csv"
    code, out, _ = cli("export", str(target))
    assert (code, out) == (0, f"Exported 7 loans to {target}\n")
    with target.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["loan_id"] for row in rows] == [str(i) for i in range(1, 8)]
    assert rows[2]["returned_on"] == "2024-05-08" and rows[2]["fine_cents"] == "100"


def test_import_books(cli, tmp_path):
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


def test_check_clean_data(cli):
    assert cli("check") == (0, "check: no problems found\n", "")


def test_usage_error_exit_status(cli):
    code, out, _ = cli("lend", "9780767908184")
    assert code == 2 and out == ""
