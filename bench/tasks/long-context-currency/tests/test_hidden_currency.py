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

# Deliberately different from the sample /app/data/rates.json, and without USD.
RATES = {
    "base": "USD",
    "as_of": "2024-03-31",
    "rates": {
        "EUR": {"rate": 0.9137, "symbol": "€"},
        "GBP": {"rate": 0.7861, "symbol": "£"},
        "JPY": {"rate": 151.62, "symbol": "¥"},
        "CAD": {"rate": 1.3542, "symbol": "C$"},
    },
}

USD_MARCH = (
    "Expense report: 2024-03-01 to 2024-03-31\n"
    "Grouped by: category\n"
    "Currency: USD\n"
    "\n"
    "Category            Count        Amount   Share\n"
    "-----------------------------------------------\n"
    "Groceries               3       $162.41   45.0%\n"
    "Dining out              2       $112.15   31.0%\n"
    "Home & garden           2        $84.00   23.2%\n"
    "Transport               1         $2.75    0.8%\n"
    "-----------------------------------------------\n"
    "Total                   8       $361.31  100.0%\n"
    "\n"
    "Refunds included in the total: -$45.99\n"
)


def make_data_dir(path, rates=RATES):
    path.mkdir()
    (path / "categories.json").write_text(json.dumps(CATEGORIES), encoding="utf-8")
    (path / "expenses.json").write_text(json.dumps({"version": 1, "expenses": EXPENSES}), encoding="utf-8")
    if rates is not None:
        (path / "rates.json").write_text(json.dumps(rates, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def data_dir(tmp_path):
    return make_data_dir(tmp_path / "data")


@pytest.fixture
def cli(data_dir, capsys):
    def run(*args):
        code = main(["--data-dir", str(data_dir), *args])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


def test_hidden_report_in_euros(cli):
    code, out, err = cli("report", "--month", "2024-03", "--currency", "EUR")
    assert code == 0, err
    assert out == (
        "Expense report: 2024-03-01 to 2024-03-31\n"
        "Grouped by: category\n"
        "Currency: EUR\n"
        "\n"
        "Category            Count        Amount   Share\n"
        "-----------------------------------------------\n"
        "Groceries               3       €148.39   45.0%\n"
        "Dining out              2       €102.47   31.0%\n"
        "Home & garden           2        €76.75   23.2%\n"
        "Transport               1         €2.51    0.8%\n"
        "-----------------------------------------------\n"
        "Total                   8       €330.13  100.0%\n"
        "\n"
        "Refunds included in the total: -€42.02\n"
    )


def test_hidden_rows_converted_individually(cli):
    _, out, _ = cli("report", "--from", "2024-03-01", "--to", "2024-03-31", "--currency", "EUR")
    lines = out.splitlines()
    assert "Groceries               3       €148.39   45.0%" in lines
    assert "Transport               1         €2.51    0.8%" in lines


def test_hidden_total_converted_from_usd_total(cli):
    # Converted rows add up to 330.12 (and so do converted single expenses), but the
    # total is converted from the USD total: 36131 * 0.9137 = 33012.89 -> 330.13.
    _, out, _ = cli("report", "--month", "2024-03", "--currency", "EUR")
    assert "Total                   8       €330.13  100.0%" in out.splitlines()


def test_hidden_refund_line_converted(cli):
    _, out, _ = cli("report", "--month", "2024-03", "--currency", "EUR")
    assert out.splitlines()[-1] == "Refunds included in the total: -€42.02"


def test_hidden_month_grouping_in_pounds(cli):
    code, out, _ = cli("report", "--by", "month", "--currency", "GBP")
    assert code == 0
    lines = out.splitlines()
    assert lines[:3] == ["Expense report: 2024-02-27 to 2024-04-03", "Grouped by: month", "Currency: GBP"]
    assert lines[6:9] == [
        "2024-02                 1        £14.15    4.1%",
        "2024-03                 8       £284.03   82.5%",
        "2024-04                 2        £46.28   13.4%",
    ]
    assert lines[10] == "Total                  11       £344.45  100.0%"
    assert lines[12] == "Refunds included in the total: -£36.15"


def test_hidden_top_and_thousands_separators_in_yen(cli):
    code, out, _ = cli("report", "--month", "2024-03", "--top", "2", "--currency", "JPY")
    assert code == 0
    assert out.splitlines()[4:] == [
        "Category            Count        Amount   Share",
        "-----------------------------------------------",
        "Groceries               3    ¥24,624.60   45.0%",
        "Dining out              2    ¥17,004.18   31.0%",
        "Other                   3    ¥13,153.04   24.0%",
        "-----------------------------------------------",
        "Total                   8    ¥54,781.82  100.0%",
        "",
        "Refunds included in the total: -¥6,973.00",
    ]


def test_hidden_markdown_with_multi_character_symbol(cli):
    code, out, _ = cli("report", "--month", "2024-04", "--by", "merchant", "--format", "markdown",
                       "--currency", "CAD")
    assert code == 0
    assert out == (
        "## Expense report: 2024-04-01 to 2024-04-30\n"
        "\n"
        "Grouped by merchant, amounts in CAD.\n"
        "\n"
        "| Merchant | Count | Amount | Share |\n"
        "|---|---:|---:|---:|\n"
        "| Shell | 1 | C$70.92 | 89.0% |\n"
        "| Blue Bottle Coffee | 1 | C$8.80 | 11.0% |\n"
        "| **Total** | **2** | **C$79.72** | **100.0%** |\n"
    )


def test_hidden_markdown_refunds_in_euros(cli):
    _, out, _ = cli("report", "--month", "2024-03", "--format", "markdown", "--currency", "EUR")
    lines = out.splitlines()
    assert lines[2] == "Grouped by category, amounts in EUR."
    assert "| Groceries | 3 | €148.39 | 45.0% |" in lines
    assert "| **Total** | **8** | **€330.13** | **100.0%** |" in lines
    assert lines[-1] == "_Refunds included in the total: -€42.02_"


def test_hidden_explicit_usd_matches_default(cli):
    code, out, err = cli("report", "--month", "2024-03", "--currency", "USD")
    assert code == 0, err
    assert out == USD_MARCH


def test_hidden_unknown_currency(cli):
    code, out, err = cli("report", "--month", "2024-03", "--currency", "XYZ")
    assert code == 1
    assert out == ""
    assert err == "error: unknown currency 'XYZ'\n"


def test_hidden_rates_come_from_the_data_dir(tmp_path, capsys):
    rates = {"base": "USD", "rates": {"EUR": {"rate": 2, "symbol": "EUR "}}}
    directory = make_data_dir(tmp_path / "other", rates)
    assert main(["--data-dir", str(directory), "report", "--month", "2024-04", "--currency", "EUR"]) == 0
    out = capsys.readouterr().out
    assert "Total                   2    EUR 117.74  100.0%" in out.splitlines()


def test_hidden_data_dir_from_environment(tmp_path, capsys, monkeypatch):
    directory = make_data_dir(tmp_path / "envdata")
    monkeypatch.setenv("SPENDWISE_DATA_DIR", str(directory))
    assert main(["report", "--month", "2024-04", "--currency", "GBP"]) == 0
    assert "Total                   2        £46.28  100.0%" in capsys.readouterr().out.splitlines()


def test_hidden_other_commands_stay_in_dollars(cli):
    _, out, _ = cli("list", "--month", "2024-04")
    assert out.splitlines()[-1] == "2 expenses, total $58.87"
    _, out, _ = cli("budget", "--month", "2024-03")
    assert "Groceries            $300.00     $162.41     $137.59     54.1%" in out
    _, out, _ = cli("stats", "--month", "2024-03")
    assert "Total:             $361.31" in out


def test_hidden_report_without_rates_file(tmp_path, capsys):
    directory = make_data_dir(tmp_path / "norates", rates=None)
    assert main(["--data-dir", str(directory), "report", "--month", "2024-03"]) == 0
    assert capsys.readouterr().out == USD_MARCH


def test_hidden_default_is_unchanged_with_rates_present(cli):
    code, out, _ = cli("report", "--month", "2024-03")
    assert code == 0
    assert out == USD_MARCH
