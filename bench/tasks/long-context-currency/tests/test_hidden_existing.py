"""The repository's existing tests (behaviour that must not change)."""

import datetime as dt
import json

import pytest

from spendwise.cli.context import AppContext
from spendwise.cli.main import main
from spendwise.formatters.money import format_money, format_percent, format_plain
from spendwise.formatters.table import Column, render_table, truncate
from spendwise.models import Category, Expense
from spendwise.repositories import CategoryRepository, ExpenseRepository
from spendwise.services import DateRange, ExpenseFilter, ReportService
from spendwise.services.expense_service import normalize_tags
from spendwise.utils.amounts import parse_amount
from spendwise.utils.config import Settings, resolve_data_dir
from spendwise.utils.dates import iter_months, parse_date, parse_month
from spendwise.utils.errors import NotFoundError, StorageError, ValidationError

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


# --- from tests/test_cli_report.py

def test_hidden_report_by_category(cli):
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


def test_hidden_report_by_month_covers_all_dates(cli):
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


def test_hidden_report_top_folds_the_rest(cli):
    code, out, _ = cli("report", "--month", "2024-03", "--top", "2")
    assert code == 0
    assert "Other                   3        $86.75   24.0%" in out.splitlines()


def test_hidden_report_markdown(cli):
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


def test_hidden_report_no_match(cli):
    code, out, _ = cli("report", "--month", "2023-01")
    assert code == 0
    assert out == "No expenses found (from 2023-01-01, to 2023-01-31).\n"


def test_hidden_report_bad_date_is_a_user_error(cli):
    code, out, err = cli("report", "--from", "03/01/2024")
    assert code == 1
    assert out == ""
    assert err == "error: invalid date '03/01/2024': expected YYYY-MM-DD\n"


def test_hidden_report_without_refunds(cli):
    code, out, _ = cli("report", "--month", "2024-03", "--no-refunds", "--category", "home")
    assert code == 0
    assert "Home & garden           1       $129.99  100.0%" in out
    assert "Refunds" not in out


# --- from tests/test_cli_other.py

def test_hidden_list_by_amount(cli):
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


def test_hidden_list_filters_by_tag_and_merchant(cli):
    _, out, _ = cli("list", "--tag", "FAMILY")
    assert "Trader Joe's" in out and "1 expense, total $61.08" in out
    _, out, _ = cli("list", "--merchant", "whole")
    assert "2 expenses, total $101.33" in out


def test_hidden_budget(cli):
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


def test_hidden_budget_fail_over(cli):
    code, _, _ = cli("budget", "--month", "2024-03", "--fail-over")
    assert code == 3


def test_hidden_add_then_list(cli, data_dir):
    code, out, _ = cli("add", "12.5", "  Corner   Deli ", "-c", "Dining", "-d", "2024-04-05", "-t", "work,lunch")
    assert code == 0
    assert out == "Added expense #12: $12.50 at Corner Deli on 2024-04-05 (dining)\n"
    stored = json.loads((data_dir / "expenses.json").read_text(encoding="utf-8"))["expenses"][-1]
    assert stored == {"id": 12, "date": "2024-04-05", "amount_cents": 1250, "category": "dining",
                      "merchant": "Corner Deli", "tags": ["work", "lunch"]}


def test_hidden_add_unknown_category(cli):
    code, out, err = cli("add", "5", "Somewhere", "-c", "pets", "-d", "2024-04-05")
    assert code == 1
    assert out == ""
    assert err.startswith("error: unknown category 'pets' (known: ")


def test_hidden_export_csv(cli):
    code, out, _ = cli("export", "--month", "2024-04")
    assert code == 0
    assert out.splitlines() == [
        "id,date,amount_usd,category,category_name,merchant,note,tags",
        "9,2024-04-01,52.37,transport,Transport,Shell,,",
        "10,2024-04-03,6.50,dining,Dining out,Blue Bottle Coffee,,",
    ]


def test_hidden_import_csv(cli, tmp_path):
    bank = tmp_path / "bank.csv"
    bank.write_text("Date,Amount,Merchant,Category\n2024-04-10,-20.00,Shell,transport\n"
                    "2024-04-11,-3,Kiosk,snacks\n", encoding="utf-8")
    code, out, _ = cli("import", str(bank))
    assert code == 4
    assert out == ("Imported 1 expense totalling $20.00\n"
                   "  line 3: unknown category 'snacks'\n")


def test_hidden_stats(cli):
    code, out, _ = cli("stats", "--month", "2024-03")
    assert code == 0
    assert "Total:             $361.31" in out
    assert "Largest:           $129.99 at IKEA on 2024-03-15 (Home & garden)" in out
    assert "Most visited:      Whole Foods (2 visits)" in out


def test_hidden_categories(cli):
    _, out, _ = cli("categories")
    assert out.splitlines()[0] == "dining           Dining out  budget $100.00/month"


def test_hidden_data_dir_from_environment(data_dir, capsys, monkeypatch):
    monkeypatch.setenv("SPENDWISE_DATA_DIR", str(data_dir))
    assert main(["report", "--month", "2024-04"]) == 0
    assert "Total                   2        $58.87  100.0%" in capsys.readouterr().out


def test_hidden_unknown_command_is_usage_error(cli):
    with pytest.raises(SystemExit) as exc:
        cli("frobnicate")
    assert exc.value.code == 2


# --- from tests/test_services.py

@pytest.fixture
def ctx(data_dir):
    return AppContext(Settings(data_dir))


def test_hidden_normalize_tags():
    assert normalize_tags(["Work, lunch", "work", " ", "Gift"]) == ("work", "lunch", "gift")
    assert normalize_tags(None) == ()


def test_hidden_list_expenses_filters_and_sorts(ctx):
    march = ExpenseFilter(dates=DateRange.for_month("2024-03"))
    items = ctx.expense_service.list_expenses(march, sort="merchant")
    assert [e.merchant for e in items][:3] == ["City Metro", "IKEA", "IKEA"]
    assert ctx.expense_service.total_cents(march) == 36131
    with pytest.raises(ValidationError):
        ctx.expense_service.list_expenses(march, sort="colour")


def test_hidden_update_expense(ctx, data_dir):
    updated = ctx.expense_service.update_expense(3, amount="3.10", note="  day pass ", tags=["Commute"])
    assert (updated.amount_cents, updated.note, updated.tags) == (310, "day pass", ("commute",))
    stored = json.loads((data_dir / "expenses.json").read_text(encoding="utf-8"))["expenses"][2]
    assert stored["amount_cents"] == 310
    with pytest.raises(ValidationError):
        ctx.expense_service.update_expense(3)
    with pytest.raises(NotFoundError):
        ctx.expense_service.update_expense(99, amount="1")


def test_hidden_delete_expense(ctx):
    deleted = ctx.expense_service.delete_expense(7)
    assert deleted.is_refund
    assert ctx.expense_repo.count() == 10
    with pytest.raises(NotFoundError):
        ctx.expense_repo.get(7)


def test_hidden_budget_summary(ctx):
    summary = ctx.budget_service.summary("2024-03")
    assert [(line.category_id, line.spent_cents) for line in summary.lines] == [
        ("dining", 11215), ("groceries", 16241),
    ]
    assert [line.category_id for line in summary.over_budget] == ["dining"]
    assert summary.unbudgeted_cents == 8675


def test_hidden_report_by_merchant_with_top(ctx):
    report = ctx.report_service.build_report(
        ExpenseFilter(dates=DateRange.for_month("2024-03")), group_by="merchant", top=1
    )
    assert [(r.label, r.count, r.amount_cents) for r in report.rows] == [
        ("Whole Foods", 2, 10133), ("Other", 6, 25998),
    ]
    assert report.start == dt.date(2024, 3, 1)


def test_hidden_report_rejects_bad_grouping(ctx):
    with pytest.raises(ValidationError):
        ctx.report_service.build_report(group_by="weekday")


def test_hidden_import_dry_run_saves_nothing(ctx):
    report = ctx.import_service.run("date,amount,merchant\n2024-04-20,-9.99,Kiosk\n", dry_run=True)
    assert [e.amount_cents for e in report.imported] == [999]
    assert ctx.expense_repo.count() == 11


def test_hidden_import_requires_columns(ctx):
    with pytest.raises(ValidationError, match="missing columns: merchant"):
        ctx.import_service.parse("date,amount\n2024-01-01,1\n")


def test_hidden_export_json(ctx):
    data = json.loads(ctx.export_service.render(ExpenseFilter(tag="family"), "json"))
    assert data == [{
        "id": 4, "date": "2024-03-09", "amount_cents": 6108, "category": "groceries",
        "merchant": "Trader Joe's", "tags": ["family"], "amount_usd": "61.08",
        "category_name": "Groceries",
    }]


def test_hidden_resolve_data_dir(tmp_path):
    assert resolve_data_dir(str(tmp_path), {}) == tmp_path
    assert resolve_data_dir(None, {"SPENDWISE_DATA_DIR": str(tmp_path)}) == tmp_path
    assert resolve_data_dir(None, {}).name == "data"


# --- from tests/test_units.py

@pytest.mark.parametrize("cents,text", [(0, "$0.00"), (5, "$0.05"), (123456, "$1,234.56"), (-500, "-$5.00")])
def test_hidden_format_money(cents, text):
    assert format_money(cents) == text


def test_hidden_format_plain_and_percent():
    assert format_plain(-123456) == "-1234.56"
    assert format_percent(42.26) == "42.3%"
    assert format_percent(100) == "100.0%"


@pytest.mark.parametrize("text,cents", [("12", 1200), ("12.5", 1250), ("$1,234.56", 123456), ("-5", -500)])
def test_hidden_parse_amount(text, cents):
    assert parse_amount(text) == cents


@pytest.mark.parametrize("text", ["", "0", "12.345", "abc", "1,23"])
def test_hidden_parse_amount_rejects(text):
    with pytest.raises(ValidationError):
        parse_amount(text)


def test_hidden_dates():
    assert parse_date("2024-02-29") == dt.date(2024, 2, 29)
    assert parse_month("2024-02") == (dt.date(2024, 2, 1), dt.date(2024, 2, 29))
    assert list(iter_months(dt.date(2023, 11, 5), dt.date(2024, 2, 1))) == ["2023-11", "2023-12", "2024-01", "2024-02"]
    with pytest.raises(ValidationError):
        parse_date("2024-2-1")
    with pytest.raises(ValidationError):
        parse_month("2024-13")


def test_hidden_table_grows_and_truncates():
    cols = [Column("Name", 5), Column("N", 3, "right")]
    assert render_table(cols, [["abcdefgh", "1"]]) == ["Name        N", "-------------", "abcdefgh    1"]
    assert render_table(cols, [["abcdefgh", "1"]], truncate_first=True) == ["Name     N", "----------", "abcd~    1"]
    assert truncate("abc", 3) == "abc"


def test_hidden_expense_validation():
    with pytest.raises(ValidationError):
        Expense(1, dt.date(2024, 1, 1), 0, "groceries", "Shop")
    with pytest.raises(ValidationError):
        Expense(1, dt.date(2024, 1, 1), 100, "groceries", "   ")
    e = Expense(1, dt.date(2024, 1, 1), -100, "groceries", "Shop", tags=("Gift",))
    assert e.is_refund and e.has_tag("gift") and e.month == "2024-01"
    assert Expense.from_dict(e.to_dict()) == e


def test_hidden_category_validation():
    with pytest.raises(ValidationError):
        Category("Bad Id", "Bad")
    assert Category.from_dict({"id": "pets"}).name == "Pets"


def test_hidden_date_range():
    with pytest.raises(ValidationError):
        DateRange(dt.date(2024, 2, 1), dt.date(2024, 1, 1))
    assert DateRange.for_month("2024-03").contains(dt.date(2024, 3, 31))


def test_hidden_repository_round_trip(tmp_path):
    repo = ExpenseRepository(tmp_path)
    assert repo.all() == []
    stored = repo.add(Expense(0, dt.date(2024, 1, 2), 999, "groceries", "Shop"))
    assert stored.id == 1
    assert ExpenseRepository(tmp_path).get(1) == stored


def test_hidden_repository_reports_bad_json(tmp_path):
    (tmp_path / "expenses.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(StorageError, match="invalid JSON"):
        ExpenseRepository(tmp_path).all()


def test_hidden_report_service_shares(data_dir):
    service = ReportService(ExpenseRepository(data_dir), CategoryRepository(data_dir))
    report = service.build_report(ExpenseFilter(DateRange.for_month("2024-03")))
    assert report.total_cents == 36131
    assert report.refunds_cents == -4599
    assert [(r.label, r.amount_cents) for r in report.rows][:2] == [("Groceries", 16241), ("Dining out", 11215)]
    assert report.row("Transport").share == 0.8
