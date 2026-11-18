import json

import pytest

from spendwise.cli.main import main

CATEGORIES = [
    {"id": "groceries", "name": "Groceries", "monthly_budget_cents": 30000},
    {"id": "dining", "name": "Dining out", "monthly_budget_cents": 10000},
    {"id": "transport", "name": "Transport"},
    {"id": "home", "name": "Home & garden"},
]

EXPENSES = [
    {"id": 1, "date": "2024-03-02", "amount_cents": 5420, "category": "groceries", "merchant": "Whole Foods"},
    {"id": 2, "date": "2024-03-03", "amount_cents": 2375, "category": "dining", "merchant": "Pho Saigon"},
    {"id": 3, "date": "2024-03-05", "amount_cents": 275, "category": "transport", "merchant": "City Metro"},
    {"id": 4, "date": "2024-03-09", "amount_cents": 6108, "category": "groceries", "merchant": "Trader Joe's",
     "tags": ["family"]},
    {"id": 5, "date": "2024-03-12", "amount_cents": 8840, "category": "dining", "merchant": "Luigi's Trattoria",
     "note": "birthday"},
    {"id": 6, "date": "2024-03-15", "amount_cents": 12999, "category": "home", "merchant": "IKEA"},
    {"id": 7, "date": "2024-03-18", "amount_cents": -4599, "category": "home", "merchant": "IKEA",
     "note": "returned lamp"},
    {"id": 8, "date": "2024-03-22", "amount_cents": 4713, "category": "groceries", "merchant": "Whole Foods"},
    {"id": 9, "date": "2024-04-01", "amount_cents": 5237, "category": "transport", "merchant": "Shell"},
    {"id": 10, "date": "2024-04-03", "amount_cents": 650, "category": "dining", "merchant": "Blue Bottle Coffee"},
    {"id": 11, "date": "2024-02-27", "amount_cents": 1800, "category": "groceries", "merchant": "Farmers market"},
]


@pytest.fixture
def data_dir(tmp_path):
    """A data directory with a small, known set of categories and expenses."""
    directory = tmp_path / "data"
    directory.mkdir()
    (directory / "categories.json").write_text(json.dumps(CATEGORIES), encoding="utf-8")
    (directory / "expenses.json").write_text(
        json.dumps({"version": 1, "expenses": EXPENSES}), encoding="utf-8"
    )
    return directory


@pytest.fixture
def cli(data_dir, capsys):
    """Run the CLI against ``data_dir``; returns (exit status, stdout, stderr)."""

    def run(*args):
        code = main(["--data-dir", str(data_dir), *args])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run
