import json

import pytest

from spendwise.cli.main import main


def test_list_by_amount(cli):
    code, out, _ = cli("list", "--month", "2024-03", "--sort", "amount", "--limit", "3")
    assert code == 0
    assert out == (
        " ID  Date        Category        Merchant                      Amount\n"
        "---------------------------------------------------------------------\n"
        "  6  2024-03-15  Home & garden   IKEA                         $129.99\n"
        "  5  2024-03-12  Dining out      Luigi's Trattoria             $88.40\n"
        "  4  2024-03-09  Groceries       Trader Joe's                  $61.08\n"
        "\n"
        "3 expenses, total $279.47\n"
    )


def test_list_filters_by_tag_and_merchant(cli):
    _, out, _ = cli("list", "--tag", "FAMILY")
    assert "Trader Joe's" in out and "1 expense, total $61.08" in out
    _, out, _ = cli("list", "--merchant", "whole")
    assert "2 expenses, total $101.33" in out


def test_budget(cli):
    code, out, _ = cli("budget", "--month", "2024-03")
    assert code == 0
    assert out == (
        "Budget for 2024-03\n"
        "\n"
        "Category              Budget       Spent   Remaining      Used\n"
        "--------------------------------------------------------------\n"
        "Dining out           $100.00     $112.15     -$12.15  112.1% !\n"
        "Groceries            $300.00     $162.41     $137.59     54.1%\n"
        "--------------------------------------------------------------\n"
        "Total                $400.00     $274.56     $125.44     68.6%\n"
        "\n"
        "Spending outside budgeted categories: $86.75\n"
        "\n"
        "Over budget: Dining out\n"
    )


def test_budget_fail_over(cli):
    code, _, _ = cli("budget", "--month", "2024-03", "--fail-over")
    assert code == 3


def test_add_then_list(cli, data_dir):
    code, out, _ = cli("add", "12.5", "  Corner   Deli ", "-c", "Dining", "-d", "2024-04-05", "-t", "work,lunch")
    assert code == 0
    assert out == "Added expense #12: $12.50 at Corner Deli on 2024-04-05 (dining)\n"
    stored = json.loads((data_dir / "expenses.json").read_text(encoding="utf-8"))["expenses"][-1]
    assert stored == {"id": 12, "date": "2024-04-05", "amount_cents": 1250, "category": "dining",
                      "merchant": "Corner Deli", "tags": ["work", "lunch"]}


def test_add_unknown_category(cli):
    code, out, err = cli("add", "5", "Somewhere", "-c", "pets", "-d", "2024-04-05")
    assert code == 1
    assert out == ""
    assert err.startswith("error: unknown category 'pets' (known: ")


def test_export_csv(cli):
    code, out, _ = cli("export", "--month", "2024-04")
    assert code == 0
    assert out.splitlines() == [
        "id,date,amount_usd,category,category_name,merchant,note,tags",
        "9,2024-04-01,52.37,transport,Transport,Shell,,",
        "10,2024-04-03,6.50,dining,Dining out,Blue Bottle Coffee,,",
    ]


def test_import_csv(cli, tmp_path):
    bank = tmp_path / "bank.csv"
    bank.write_text("Date,Amount,Merchant,Category\n2024-04-10,-20.00,Shell,transport\n"
                    "2024-04-11,-3,Kiosk,snacks\n", encoding="utf-8")
    code, out, _ = cli("import", str(bank))
    assert code == 4
    assert out == ("Imported 1 expense totalling $20.00\n"
                   "  line 3: unknown category 'snacks'\n")


def test_stats(cli):
    code, out, _ = cli("stats", "--month", "2024-03")
    assert code == 0
    assert "Total:             $361.31" in out
    assert "Largest:           $129.99 at IKEA on 2024-03-15 (Home & garden)" in out
    assert "Most visited:      Whole Foods (2 visits)" in out


def test_categories(cli):
    _, out, _ = cli("categories")
    assert out.splitlines()[0] == "dining           Dining out  budget $100.00/month"


def test_data_dir_from_environment(data_dir, capsys, monkeypatch):
    monkeypatch.setenv("SPENDWISE_DATA_DIR", str(data_dir))
    assert main(["report", "--month", "2024-04"]) == 0
    assert "Total                   2        $58.87  100.0%" in capsys.readouterr().out


def test_unknown_command_is_usage_error(cli):
    with pytest.raises(SystemExit) as exc:
        cli("frobnicate")
    assert exc.value.code == 2
