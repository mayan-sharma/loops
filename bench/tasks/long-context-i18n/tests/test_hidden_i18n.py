import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from shelfmate.cli.main import main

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

EN = {
    "cli.error": "error: {message}",
    "column.title": "Title",
    "column.author": "Author",
    "column.available": "Available",
    "column.email": "Email",
    "column.active_loans": "Active loans",
    "column.member": "Member",
    "column.due": "Due",
    "column.days_overdue": "Days overdue",
    "books.empty": "No books found.",
    "book.added": "Added book {isbn}: {title}",
    "members.empty": "No members registered.",
    "member.added": "Registered member #{id}: {name}",
    "loan.lent": "Lent '{title}' to {member}, due {due}.",
    "loan.returned": "Returned '{title}'.",
    "loan.returned_late": "Returned '{title}' late. Fine: {fine}",
    "loan.renewed": "Renewed '{title}' until {due}.",
    "loans.empty": "No active loans.",
    "loans.count": {"one": "{count} active loan", "other": "{count} active loans"},
    "overdue.empty": "Nothing is overdue.",
    "stats.books": "Books: {books} ({copies} copies)",
    "stats.members": "Members: {members}",
    "stats.loans": "Active loans: {active} ({overdue} overdue)",
    "stats.fines": "Fines collected: {fines}",
    "error.invalid_isbn": "invalid ISBN '{isbn}'",
    "error.duplicate_isbn": "a book with ISBN {isbn} already exists",
    "error.book_not_found": "no book with ISBN {isbn}",
    "error.member_not_found": "no member #{id}",
    "error.no_copies": "no copies of '{title}' are available",
    "error.loan_limit": "{member} already has {limit} books on loan",
    "error.not_on_loan": "'{title}' is not on loan to {member}",
    "error.renew_limit": "'{title}' has already been renewed {limit} times",
}

DE = {
    "cli.error": "Fehler: {message}",
    "column.title": "Titel",
    "column.author": "Autor",
    "column.available": "Verfügbar",
    "column.email": "E-Mail",
    "column.active_loans": "Aktive Ausleihen",
    "column.member": "Mitglied",
    "column.due": "Fällig",
    "column.days_overdue": "Tage überfällig",
    "books.empty": "Keine Bücher gefunden.",
    "book.added": "Buch {isbn} hinzugefügt: {title}",
    "members.empty": "Keine Mitglieder registriert.",
    "member.added": "Mitglied #{id} registriert: {name}",
    "loan.lent": "'{title}' an {member} verliehen, fällig am {due}.",
    "loan.returned": "'{title}' zurückgegeben.",
    "loan.returned_late": "'{title}' verspätet zurückgegeben. Gebühr: {fine}",
    "loan.renewed": "'{title}' verlängert bis {due}.",
    "loans.empty": "Keine aktiven Ausleihen.",
    "loans.count": {"one": "{count} aktive Ausleihe", "other": "{count} aktive Ausleihen"},
    "overdue.empty": "Nichts ist überfällig.",
    "stats.books": "Bücher: {books} ({copies} Exemplare)",
    "stats.members": "Mitglieder: {members}",
    "stats.loans": "Aktive Ausleihen: {active} ({overdue} überfällig)",
    "stats.fines": "Eingenommene Gebühren: {fines}",
    "error.invalid_isbn": "ungültige ISBN '{isbn}'",
    "error.duplicate_isbn": "ein Buch mit ISBN {isbn} existiert bereits",
    "error.book_not_found": "kein Buch mit ISBN {isbn}",
    "error.member_not_found": "kein Mitglied #{id}",
    "error.no_copies": "kein Exemplar von '{title}' verfügbar",
    "error.loan_limit": "{member} hat bereits {limit} Bücher ausgeliehen",
    "error.not_on_loan": "'{title}' ist nicht an {member} verliehen",
    "error.renew_limit": "'{title}' wurde bereits {limit}-mal verlängert",
}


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
    """(status, stdout, stderr) of the CLI on ``data_dir`` with today = 2024-05-20."""

    def run(*args, environ=None, today=TODAY):
        code = main(["--data-dir", str(data_dir), "--today", today, *args], environ or {})
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


@pytest.fixture
def de(cli):
    def run(*args, **kwargs):
        return cli("--lang", "de", *args, **kwargs)

    return run


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


# --- catalogs ----------------------------------------------------------------------------

@pytest.mark.parametrize("lang, expected", [("en", EN), ("de", DE)])
def test_hidden_catalog_files(lang, expected):
    catalog = read_json(Path.cwd() / "shelfmate" / "locales" / f"{lang}.json")
    for msg_id, text in expected.items():
        assert msg_id in catalog, msg_id
        if isinstance(text, dict):
            assert catalog[msg_id]["one"] == text["one"]
            assert catalog[msg_id]["other"] == text["other"]
        else:
            assert catalog[msg_id] == text, msg_id


# --- German output -----------------------------------------------------------------------

def test_hidden_german_books(de):
    code, out, err = de("books")
    assert code == 0, err
    assert out == (
        "ISBN           Titel                           Autor            Verfügbar\n"
        "-------------  ------------------------------  ---------------  ---------\n"
        "9780061120084  A Field Guide to Quiet Mach...  Priya Raman            1/3\n"
        "9781593275990  Notes from the Floodplain       Hugo Brandt            0/1\n"
        "9781843560289  Salt Roads of the North         Tomas Okafor           1/1\n"
        "9780306406157  The Lantern Keeper's Almanac    Iris Vandermeer        1/2\n"
        "9781450284578  The Unlikely Cartography of...  Ada Fernhill           1/1\n"
        "9780767908184  Winter Orchard                  Mei Lindqvist          2/2\n"
    )


def test_hidden_german_books_available_only(de):
    code, out, _ = de("books", "--available")
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "ISBN           Titel                           Autor            Verfügbar"
    assert len(lines) == 7 and "Notes from the Floodplain" not in out


def test_hidden_german_empty_lists(tmp_path, capsys):
    directory = write_data(tmp_path / "empty", books=[], members=[], loans=[])
    expected = {
        "books": "Keine Bücher gefunden.\n",
        "members": "Keine Mitglieder registriert.\n",
        "loans": "Keine aktiven Ausleihen.\n",
        "overdue": "Nichts ist überfällig.\n",
    }
    for command, text in expected.items():
        code = main(["--data-dir", str(directory), "--today", TODAY, "--lang", "de", command], {})
        assert (code, capsys.readouterr().out) == (0, text), command


def test_hidden_german_members(de):
    code, out, _ = de("members")
    assert code == 0
    assert out == (
        "ID  Name          E-Mail             Aktive Ausleihen\n"
        "--  ------------  -----------------  ----------------\n"
        " 1  Jonas Weber   jonas@example.org                 2\n"
        " 2  Amara Nwosu   -                                 1\n"
        " 3  Lena Fischer  lena@example.org                  1\n"
        " 4  Ravi Kapoor   -                                 0\n"
    )


def test_hidden_german_loans(de):
    code, out, _ = de("loans")
    assert code == 0
    assert out == (
        "Titel                           Mitglied      Fällig\n"
        "------------------------------  ------------  ----------\n"
        "The Lantern Keeper's Almanac    Jonas Weber   2024-05-15\n"
        "Notes from the Floodplain       Amara Nwosu   2024-05-16\n"
        "A Field Guide to Quiet Mach...  Jonas Weber   2024-05-24\n"
        "A Field Guide to Quiet Mach...  Lena Fischer  2024-05-26\n"
        "\n"
        "4 aktive Ausleihen\n"
    )


def test_hidden_german_loans_plural_one(de):
    code, out, _ = de("loans", "--member", "2")
    assert code == 0
    assert out == (
        "Titel                      Mitglied     Fällig\n"
        "-------------------------  -----------  ----------\n"
        "Notes from the Floodplain  Amara Nwosu  2024-05-16\n"
        "\n"
        "1 aktive Ausleihe\n"
    )
    _, out, _ = de("loans", "--member", "1")
    assert out.splitlines()[-1] == "2 aktive Ausleihen"
    _, out, _ = de("loans", "--member", "4")
    assert out == "Keine aktiven Ausleihen.\n"


def test_hidden_german_overdue(de):
    code, out, _ = de("overdue")
    assert code == 0
    assert out == (
        "Titel                         Mitglied     Fällig      Tage überfällig\n"
        "----------------------------  -----------  ----------  ---------------\n"
        "The Lantern Keeper's Almanac  Jonas Weber  2024-05-15                5\n"
        "Notes from the Floodplain     Amara Nwosu  2024-05-16                4\n"
    )
    assert de("overdue", today="2024-05-14") == (0, "Nichts ist überfällig.\n", "")


def test_hidden_german_stats(de):
    assert de("stats") == (0, (
        "Bücher: 6 (10 Exemplare)\n"
        "Mitglieder: 4\n"
        "Aktive Ausleihen: 4 (2 überfällig)\n"
        "Eingenommene Gebühren: €4.50\n"
    ), "")


def test_hidden_german_add_book_and_member(de, data_dir):
    assert de("add-book", "978-1-86197-271-2", "Paper Lanterns", "--author", "Ruth Achebe") == (
        0, "Buch 9781861972712 hinzugefügt: Paper Lanterns\n", "")
    assert de("add-member", "Sofia Brandt") == (0, "Mitglied #5 registriert: Sofia Brandt\n", "")
    assert [b["isbn"] for b in read_json(data_dir / "books.json")["books"]][-1] == "9781861972712"
    assert read_json(data_dir / "members.json")["members"][-1] == {"id": 5, "name": "Sofia Brandt"}


def test_hidden_german_lend_renew_return(de):
    assert de("lend", "9780767908184", "4") == (
        0, "'Winter Orchard' an Ravi Kapoor verliehen, fällig am 2024-06-03.\n", "")
    assert de("renew", "9780767908184", "4") == (
        0, "'Winter Orchard' verlängert bis 2024-06-17.\n", "")
    assert de("return", "9780767908184", "4") == (0, "'Winter Orchard' zurückgegeben.\n", "")


def test_hidden_german_lend_with_days(de):
    assert de("lend", "9781843560289", "4", "--days", "3") == (
        0, "'Salt Roads of the North' an Ravi Kapoor verliehen, fällig am 2024-05-23.\n", "")


def test_hidden_german_late_return(de, data_dir):
    assert de("return", "9781593275990", "2") == (
        0, "'Notes from the Floodplain' verspätet zurückgegeben. Gebühr: €1.00\n", "")
    loan = read_json(data_dir / "loans.json")["loans"][5]
    assert (loan["returned_on"], loan["fine_cents"]) == ("2024-05-20", 100)


@pytest.mark.parametrize("args, message", [
    (("add-book", "12345", "X", "--author", "Y"), "ungültige ISBN '12345'"),
    (("add-book", "9780306406157", "Again", "--author", "Y"),
     "ein Buch mit ISBN 9780306406157 existiert bereits"),
    (("lend", "9781861972712", "1"), "kein Buch mit ISBN 9781861972712"),
    (("lend", "9780767908184", "9"), "kein Mitglied #9"),
    (("lend", "9781593275990", "4"), "kein Exemplar von 'Notes from the Floodplain' verfügbar"),
    (("return", "9780767908184", "4"), "'Winter Orchard' ist nicht an Ravi Kapoor verliehen"),
    (("renew", "9780061120084", "3"), "'A Field Guide to Quiet Machines' wurde bereits 2-mal verlängert"),
    (("loans", "--member", "12"), "kein Mitglied #12"),
], ids=["invalid_isbn", "duplicate_isbn", "book_not_found", "member_not_found", "no_copies",
        "not_on_loan", "renew_limit", "loans_member_not_found"])
def test_hidden_german_errors(de, args, message):
    assert de(*args) == (1, "", f"Fehler: {message}\n")


def test_hidden_german_loan_limit(de):
    assert de("lend", "9780767908184", "1")[0] == 0
    assert de("lend", "9781843560289", "1") == (
        1, "", "Fehler: Jonas Weber hat bereits 3 Bücher ausgeliehen\n")


def test_hidden_german_unlisted_errors_keep_english_text(de):
    assert de("add-member", "   ") == (1, "", "Fehler: member name must not be empty\n")
    assert de("lend", "9780767908184", "4", "--days", "90") == (
        1, "", "Fehler: loan period must be between 1 and 60 days\n")


# --- choosing the language ---------------------------------------------------------------

def test_hidden_env_variable_selects_german(cli):
    code, out, _ = cli("stats", environ={"SHELFMATE_LANG": "de"})
    assert code == 0
    assert out.splitlines()[0] == "Bücher: 6 (10 Exemplare)"


def test_hidden_flag_wins_over_env(cli):
    _, out, _ = cli("--lang", "en", "stats", environ={"SHELFMATE_LANG": "de"})
    assert out.splitlines()[0] == "Books: 6 (10 copies)"
    _, out, _ = cli("--lang", "de", "stats", environ={"SHELFMATE_LANG": "en"})
    assert out.splitlines()[0] == "Bücher: 6 (10 Exemplare)"


def test_hidden_env_errors_in_german(cli):
    assert cli("lend", "9780767908184", "9", environ={"SHELFMATE_LANG": "de"}) == (
        1, "", "Fehler: kein Mitglied #9\n")


def test_hidden_empty_env_means_english(cli):
    _, out, _ = cli("stats", environ={"SHELFMATE_LANG": ""})
    assert out.splitlines()[0] == "Books: 6 (10 copies)"


def test_hidden_explicit_english_is_unchanged(cli):
    for args in (("books",), ("members",), ("loans",), ("overdue",), ("stats",),
                 ("lend", "9780767908184", "9")):
        assert cli("--lang", "en", *args) == cli(*args), args


def test_hidden_unsupported_language_flag(cli, data_dir):
    before = (data_dir / "members.json").read_text(encoding="utf-8")
    assert cli("--lang", "fr", "add-member", "Zoe Martin") == (
        2, "", "error: unsupported language 'fr' (choose from en, de)\n")
    assert (data_dir / "members.json").read_text(encoding="utf-8") == before


def test_hidden_unsupported_language_env(cli):
    assert cli("stats", environ={"SHELFMATE_LANG": "DE"}) == (
        2, "", "error: unsupported language 'DE' (choose from en, de)\n")


def test_hidden_admin_commands_stay_english(de, tmp_path):
    target = tmp_path / "loans.csv"
    assert de("export", str(target)) == (0, f"Exported 7 loans to {target}\n", "")
    assert target.read_text(encoding="utf-8").splitlines()[0] == (
        "loan_id,isbn,title,member_id,member,lent_on,due,returned_on,renewals,fine_cents")
    assert de("check") == (0, "check: no problems found\n", "")


# --- catalogs are data -------------------------------------------------------------------

def copy_repo(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(Path.cwd() / "shelfmate", repo / "shelfmate",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return repo


def run_copy(repo, data_dir, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SHELFMATE_")}
    env.update(PYTHONPATH=str(repo), PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-m", "shelfmate", "--data-dir", str(data_dir), "--today", TODAY, *args],
        cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    return proc.returncode, proc.stdout, proc.stderr


def edit_de(repo, change):
    path = repo / "shelfmate" / "locales" / "de.json"
    catalog = read_json(path)
    change(catalog)
    path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")


def test_hidden_missing_german_message_falls_back_to_english(tmp_path, data_dir):
    repo = copy_repo(tmp_path)
    edit_de(repo, lambda c: c.pop("stats.members"))
    code, out, err = run_copy(repo, data_dir, "--lang", "de", "stats")
    assert code == 0, err
    assert out.splitlines() == [
        "Bücher: 6 (10 Exemplare)",
        "Members: 4",
        "Aktive Ausleihen: 4 (2 überfällig)",
        "Eingenommene Gebühren: €4.50",
    ]


def test_hidden_missing_german_error_falls_back_to_english(tmp_path, data_dir):
    repo = copy_repo(tmp_path)
    edit_de(repo, lambda c: c.pop("error.member_not_found"))
    assert run_copy(repo, data_dir, "--lang", "de", "lend", "9780767908184", "9") == (
        1, "", "Fehler: no member #9\n")


def test_hidden_german_texts_come_from_catalog(tmp_path, data_dir):
    repo = copy_repo(tmp_path)

    def change(catalog):
        catalog["book.added"] = "NEU: {title} ({isbn})"
        catalog["loans.count"] = {"one": "genau {count} Ausleihe", "other": "insgesamt {count}"}

    edit_de(repo, change)
    code, out, err = run_copy(repo, data_dir, "--lang", "de", "add-book", "9780393322781",
                              "Tidewater", "--author", "Nils Haugen")
    assert (code, out) == (0, "NEU: Tidewater (9780393322781)\n"), err
    _, out, _ = run_copy(repo, data_dir, "--lang", "de", "loans")
    assert out.splitlines()[-1] == "insgesamt 4"
    _, out, _ = run_copy(repo, data_dir, "--lang", "de", "loans", "--member", "3")
    assert out.splitlines()[-1] == "genau 1 Ausleihe"
