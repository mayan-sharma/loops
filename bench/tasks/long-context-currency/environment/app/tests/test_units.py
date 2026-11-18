import datetime as dt

import pytest

from spendwise.formatters.money import format_money, format_percent, format_plain
from spendwise.formatters.table import Column, render_table, truncate
from spendwise.models import Category, Expense
from spendwise.repositories import CategoryRepository, ExpenseRepository
from spendwise.services import DateRange, ExpenseFilter, ReportService
from spendwise.utils.amounts import parse_amount
from spendwise.utils.dates import iter_months, parse_date, parse_month
from spendwise.utils.errors import StorageError, ValidationError


@pytest.mark.parametrize("cents,text", [(0, "$0.00"), (5, "$0.05"), (123456, "$1,234.56"), (-500, "-$5.00")])
def test_format_money(cents, text):
    assert format_money(cents) == text


def test_format_plain_and_percent():
    assert format_plain(-123456) == "-1234.56"
    assert format_percent(42.26) == "42.3%"
    assert format_percent(100) == "100.0%"


@pytest.mark.parametrize("text,cents", [("12", 1200), ("12.5", 1250), ("$1,234.56", 123456), ("-5", -500)])
def test_parse_amount(text, cents):
    assert parse_amount(text) == cents


@pytest.mark.parametrize("text", ["", "0", "12.345", "abc", "1,23"])
def test_parse_amount_rejects(text):
    with pytest.raises(ValidationError):
        parse_amount(text)


def test_dates():
    assert parse_date("2024-02-29") == dt.date(2024, 2, 29)
    assert parse_month("2024-02") == (dt.date(2024, 2, 1), dt.date(2024, 2, 29))
    assert list(iter_months(dt.date(2023, 11, 5), dt.date(2024, 2, 1))) == ["2023-11", "2023-12", "2024-01", "2024-02"]
    with pytest.raises(ValidationError):
        parse_date("2024-2-1")
    with pytest.raises(ValidationError):
        parse_month("2024-13")


def test_table_grows_and_truncates():
    cols = [Column("Name", 5), Column("N", 3, "right")]
    assert render_table(cols, [["abcdefgh", "1"]]) == ["Name        N", "-------------", "abcdefgh    1"]
    assert render_table(cols, [["abcdefgh", "1"]], truncate_first=True) == ["Name     N", "----------", "abcd~    1"]
    assert truncate("abc", 3) == "abc"


def test_expense_validation():
    with pytest.raises(ValidationError):
        Expense(1, dt.date(2024, 1, 1), 0, "groceries", "Shop")
    with pytest.raises(ValidationError):
        Expense(1, dt.date(2024, 1, 1), 100, "groceries", "   ")
    e = Expense(1, dt.date(2024, 1, 1), -100, "groceries", "Shop", tags=("Gift",))
    assert e.is_refund and e.has_tag("gift") and e.month == "2024-01"
    assert Expense.from_dict(e.to_dict()) == e


def test_category_validation():
    with pytest.raises(ValidationError):
        Category("Bad Id", "Bad")
    assert Category.from_dict({"id": "pets"}).name == "Pets"


def test_date_range():
    with pytest.raises(ValidationError):
        DateRange(dt.date(2024, 2, 1), dt.date(2024, 1, 1))
    assert DateRange.for_month("2024-03").contains(dt.date(2024, 3, 31))


def test_repository_round_trip(tmp_path):
    repo = ExpenseRepository(tmp_path)
    assert repo.all() == []
    stored = repo.add(Expense(0, dt.date(2024, 1, 2), 999, "groceries", "Shop"))
    assert stored.id == 1
    assert ExpenseRepository(tmp_path).get(1) == stored


def test_repository_reports_bad_json(tmp_path):
    (tmp_path / "expenses.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(StorageError, match="invalid JSON"):
        ExpenseRepository(tmp_path).all()


def test_report_service_shares(data_dir):
    service = ReportService(ExpenseRepository(data_dir), CategoryRepository(data_dir))
    report = service.build_report(ExpenseFilter(DateRange.for_month("2024-03")))
    assert report.total_cents == 36131
    assert report.refunds_cents == -4599
    assert [(r.label, r.amount_cents) for r in report.rows][:2] == [("Groceries", 16241), ("Dining out", 11215)]
    assert report.row("Transport").share == 0.8
