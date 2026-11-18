def test_report_by_category(cli):
    code, out, err = cli("report", "--from", "2024-03-01", "--to", "2024-03-31")
    assert code == 0, err
    assert out == (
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


def test_report_by_month_covers_all_dates(cli):
    code, out, _ = cli("report", "--by", "month")
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "Expense report: 2024-02-27 to 2024-04-03"
    assert lines[1] == "Grouped by: month"
    assert lines[6:9] == [
        "2024-02                 1        $18.00    4.1%",
        "2024-03                 8       $361.31   82.5%",
        "2024-04                 2        $58.87   13.4%",
    ]
    assert lines[10] == "Total                  11       $438.18  100.0%"


def test_report_top_folds_the_rest(cli):
    code, out, _ = cli("report", "--month", "2024-03", "--top", "2")
    assert code == 0
    assert "Other                   3        $86.75   24.0%" in out.splitlines()


def test_report_markdown(cli):
    code, out, _ = cli("report", "--month", "2024-04", "--by", "merchant", "--format", "markdown")
    assert code == 0
    assert out == (
        "## Expense report: 2024-04-01 to 2024-04-30\n"
        "\n"
        "Grouped by merchant, amounts in USD.\n"
        "\n"
        "| Merchant | Count | Amount | Share |\n"
        "|---|---:|---:|---:|\n"
        "| Shell | 1 | $52.37 | 89.0% |\n"
        "| Blue Bottle Coffee | 1 | $6.50 | 11.0% |\n"
        "| **Total** | **2** | **$58.87** | **100.0%** |\n"
    )


def test_report_no_match(cli):
    code, out, _ = cli("report", "--month", "2023-01")
    assert code == 0
    assert out == "No expenses found (from 2023-01-01, to 2023-01-31).\n"


def test_report_bad_date_is_a_user_error(cli):
    code, out, err = cli("report", "--from", "03/01/2024")
    assert code == 1
    assert out == ""
    assert err == "error: invalid date '03/01/2024': expected YYYY-MM-DD\n"


def test_report_without_refunds(cli):
    code, out, _ = cli("report", "--month", "2024-03", "--no-refunds", "--category", "home")
    assert code == 0
    assert "Home & garden           1       $129.99  100.0%" in out
    assert "Refunds" not in out
