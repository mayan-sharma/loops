import json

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
