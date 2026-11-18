import datetime as dt

import pytest

from ledgerlite import Money, Posting, Transaction, UnbalancedTransaction


def test_balanced_transaction():
    txn = Transaction("2024-01-02", "  Coffee  ", [
        Posting("expenses:coffee", Money(450)),
        Posting("assets:cash", Money(-450)),
    ])
    assert txn.date == dt.date(2024, 1, 2)
    assert txn.description == "Coffee"
    assert txn.accounts() == ["assets:cash", "expenses:coffee"]


def test_unbalanced_transaction():
    with pytest.raises(UnbalancedTransaction, match="does not balance: 0.01 USD"):
        Transaction("2024-01-02", "Oops", [
            Posting("expenses:coffee", Money(451)),
            Posting("assets:cash", Money(-450)),
        ])


def test_needs_two_postings():
    with pytest.raises(ValueError):
        Transaction("2024-01-02", "Half", [Posting("assets:cash", Money(0))])


def test_unknown_account_changes_nothing(ledger):
    with pytest.raises(KeyError):
        ledger.record("2024-03-09", "Typo", [
            ("assets:bank", Money(-100)),
            ("expenses:rnet", Money(100)),
        ])
    assert ledger.balance("assets:bank") == Money(25000)
    assert len(ledger.transactions()) == 3


def test_transactions_sorted_by_date(ledger):
    assert [t.description for t in ledger.transactions()] == [
        "Invoice 1001",
        "Customer payment 1001",
        "Rent March",
    ]
    assert ledger.is_balanced()
