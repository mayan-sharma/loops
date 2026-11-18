import pytest

from ledgerlite import Money
from ledgerlite.accounts import Account
from ledgerlite.transactions import Posting


def test_balances(ledger):
    assert ledger.balance("assets:bank") == Money(25000)
    assert ledger.balance("income:sales") == Money(-120000)
    assert ledger.account("income:sales").normal_balance() == Money(120000)
    assert ledger.account("assets:receivable").balance().is_zero()


def test_postings_are_listed(ledger):
    bank = ledger.account("assets:bank")
    assert [p.amount for p in bank.postings()] == [Money(-95000), Money(120000)]


def test_root():
    assert Account("expenses:office:coffee", "expense").root == "expenses"


@pytest.mark.parametrize("name", ["Assets", "assets::bank", "1bank", "assets:", ""])
def test_invalid_names(name):
    with pytest.raises(ValueError):
        Account(name, "asset")


def test_unknown_kind():
    with pytest.raises(ValueError):
        Account("assets:bank", "cash")


def test_add_posting_checks():
    acct = Account("assets:bank", "asset")
    with pytest.raises(TypeError):
        acct.add_posting(("assets:bank", Money(1)))
    with pytest.raises(ValueError):
        acct.add_posting(Posting("assets:cash", Money(1)))
    with pytest.raises(ValueError):
        acct.add_posting(Posting("assets:bank", Money(1, "EUR")))
