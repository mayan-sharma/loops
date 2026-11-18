import datetime as dt

import pytest

from shelfmate.cli.context import AppContext
from shelfmate.errors import LoanError, NotFoundError, ValidationError
from shelfmate.services.fines import late_fee_cents
from shelfmate.utils.config import Settings

TODAY = dt.date(2024, 5, 20)


@pytest.fixture
def ctx(data_dir):
    return AppContext(data_dir, TODAY)


def test_lend_respects_member_limit(ctx):
    ctx.loans.lend("9780767908184", 1)
    with pytest.raises(LoanError, match="Jonas Weber already has 3 books on loan"):
        ctx.loans.lend("9781843560289", 1)


def test_lend_rejects_out_of_range_period(ctx):
    with pytest.raises(ValidationError, match="between 1 and 60 days"):
        ctx.loans.lend("9780767908184", 4, days=61)


def test_return_requires_active_loan(ctx):
    with pytest.raises(LoanError, match="is not on loan to Ravi Kapoor"):
        ctx.loans.return_book("9780767908184", 4)


def test_unknown_member_and_book(ctx):
    with pytest.raises(NotFoundError, match=r"no member #42"):
        ctx.members.get(42)
    with pytest.raises(NotFoundError, match="no book with ISBN 9780393322781"):
        ctx.catalog.get_book("978-0-393-32278-1")


def test_duplicate_isbn(ctx):
    with pytest.raises(ValidationError, match="a book with ISBN 9780306406157 already exists"):
        ctx.catalog.add_book("9780306406157", "Again", "Someone")


def test_overdue_order(ctx):
    assert [e.loan.id for e in ctx.loans.overdue()] == [1, 6]


def test_stats(ctx):
    stats = ctx.reports.stats()
    assert (stats.books, stats.copies, stats.members) == (6, 10, 4)
    assert (stats.active_loans, stats.overdue_loans, stats.fines_cents) == (4, 2, 450)


@pytest.mark.parametrize("returned, fee", [
    (dt.date(2024, 5, 15), 0),
    (dt.date(2024, 5, 16), 25),
    (dt.date(2024, 5, 29), 350),
    (dt.date(2024, 7, 1), 500),
])
def test_late_fee(returned, fee):
    assert late_fee_cents(dt.date(2024, 5, 15), returned, Settings()) == fee
