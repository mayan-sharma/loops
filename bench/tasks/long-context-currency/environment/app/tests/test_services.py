import datetime as dt
import json

import pytest

from spendwise.cli.context import AppContext
from spendwise.services import DateRange, ExpenseFilter
from spendwise.services.expense_service import normalize_tags
from spendwise.utils.config import Settings, resolve_data_dir
from spendwise.utils.errors import NotFoundError, ValidationError


@pytest.fixture
def ctx(data_dir):
    return AppContext(Settings(data_dir))


def test_normalize_tags():
    assert normalize_tags(["Work, lunch", "work", " ", "Gift"]) == ("work", "lunch", "gift")
    assert normalize_tags(None) == ()


def test_list_expenses_filters_and_sorts(ctx):
    march = ExpenseFilter(dates=DateRange.for_month("2024-03"))
    items = ctx.expense_service.list_expenses(march, sort="merchant")
    assert [e.merchant for e in items][:3] == ["City Metro", "IKEA", "IKEA"]
    assert ctx.expense_service.total_cents(march) == 36131
    with pytest.raises(ValidationError):
        ctx.expense_service.list_expenses(march, sort="colour")


def test_update_expense(ctx, data_dir):
    updated = ctx.expense_service.update_expense(3, amount="3.10", note="  day pass ", tags=["Commute"])
    assert (updated.amount_cents, updated.note, updated.tags) == (310, "day pass", ("commute",))
    stored = json.loads((data_dir / "expenses.json").read_text(encoding="utf-8"))["expenses"][2]
    assert stored["amount_cents"] == 310
    with pytest.raises(ValidationError):
        ctx.expense_service.update_expense(3)
    with pytest.raises(NotFoundError):
        ctx.expense_service.update_expense(99, amount="1")


def test_delete_expense(ctx):
    deleted = ctx.expense_service.delete_expense(7)
    assert deleted.is_refund
    assert ctx.expense_repo.count() == 10
    with pytest.raises(NotFoundError):
        ctx.expense_repo.get(7)


def test_budget_summary(ctx):
    summary = ctx.budget_service.summary("2024-03")
    assert [(line.category_id, line.spent_cents) for line in summary.lines] == [
        ("dining", 11215), ("groceries", 16241),
    ]
    assert [line.category_id for line in summary.over_budget] == ["dining"]
    assert summary.unbudgeted_cents == 8675


def test_report_by_merchant_with_top(ctx):
    report = ctx.report_service.build_report(
        ExpenseFilter(dates=DateRange.for_month("2024-03")), group_by="merchant", top=1
    )
    assert [(r.label, r.count, r.amount_cents) for r in report.rows] == [
        ("Whole Foods", 2, 10133), ("Other", 6, 25998),
    ]
    assert report.start == dt.date(2024, 3, 1)


def test_report_rejects_bad_grouping(ctx):
    with pytest.raises(ValidationError):
        ctx.report_service.build_report(group_by="weekday")


def test_import_dry_run_saves_nothing(ctx):
    report = ctx.import_service.run("date,amount,merchant\n2024-04-20,-9.99,Kiosk\n", dry_run=True)
    assert [e.amount_cents for e in report.imported] == [999]
    assert ctx.expense_repo.count() == 11


def test_import_requires_columns(ctx):
    with pytest.raises(ValidationError, match="missing columns: merchant"):
        ctx.import_service.parse("date,amount\n2024-01-01,1\n")


def test_export_json(ctx):
    data = json.loads(ctx.export_service.render(ExpenseFilter(tag="family"), "json"))
    assert data == [{
        "id": 4, "date": "2024-03-09", "amount_cents": 6108, "category": "groceries",
        "merchant": "Trader Joe's", "tags": ["family"], "amount_usd": "61.08",
        "category_name": "Groceries",
    }]


def test_resolve_data_dir(tmp_path):
    assert resolve_data_dir(str(tmp_path), {}) == tmp_path
    assert resolve_data_dir(None, {"SPENDWISE_DATA_DIR": str(tmp_path)}) == tmp_path
    assert resolve_data_dir(None, {}).name == "data"
