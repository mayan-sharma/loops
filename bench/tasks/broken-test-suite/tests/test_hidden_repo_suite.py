"""The repository's own test suite (must keep passing after the fix)."""

import datetime as dt

import pytest

from ledgerlite import Ledger, Money, Posting, Transaction, UnbalancedTransaction
from ledgerlite.accounts import Account
from ledgerlite.importers import import_bank_csv
from ledgerlite.money import total
from ledgerlite.reports import render_statement, render_trial_balance, trial_balance
from ledgerlite.reports.formatting import format_money, truncate


@pytest.fixture
def ledger():
    led = Ledger("ACME")
    led.open_account("assets:bank", kind="asset")
    led.open_account("assets:receivable", kind="asset")
    led.open_account("income:sales", kind="income")
    led.open_account("expenses:rent", kind="expense")
    led.open_account("expenses:software", kind="expense")
    led.open_account("equity:suspense", kind="equity")
    led.record("2024-03-01", "Invoice 1001", [
        ("assets:receivable", Money.parse("1,200.00")),
        ("income:sales", Money.parse("-1200")),
    ])
    led.record("2024-03-05", "Rent March", [
        ("expenses:rent", Money.parse("950.00")),
        ("assets:bank", Money.parse("-950.00")),
    ])
    led.record("2024-03-03", "Customer payment 1001", [
        ("assets:bank", Money.parse("1200.00")),
        ("assets:receivable", Money.parse("-1200.00")),
    ])
    return led


# --- copied from tests/test_money.py

@pytest.mark.parametrize(
    "text,cents",
    [
        ("12", 1200),
        ("12.5", 1250),
        ("-0.07", -7),
        ("1,234.50", 123450),
        ("(12.00)", -1200),
        (" +3.10 ", 310),
    ],
)
def test_hidden_parse(text, cents):
    assert Money.parse(text) == Money(cents, "USD")


@pytest.mark.parametrize("text", ["", "12.345", "1,23.00", "abc", "--1"])
def test_hidden_parse_rejects(text):
    with pytest.raises(ValueError):
        Money.parse(text)


def test_hidden_arithmetic():
    a, b = Money(1000), Money(250)
    assert a + b == Money(1250)
    assert a - b == Money(750)
    assert -a == Money(-1000)
    assert b * 3 == Money(750)


def test_hidden_currency_mismatch():
    with pytest.raises(ValueError):
        Money(100, "USD") + Money(100, "EUR")


def test_hidden_str_and_total():
    assert str(Money(-705, "EUR")) == "-7.05 EUR"
    assert total([Money(1), Money(2), Money(3)]) == Money(6)


# --- copied from tests/test_accounts.py

def test_hidden_balances(ledger):
    assert ledger.balance("assets:bank") == Money(25000)
    assert ledger.balance("income:sales") == Money(-120000)
    assert ledger.account("income:sales").normal_balance() == Money(120000)
    assert ledger.account("assets:receivable").balance().is_zero()


def test_hidden_postings_are_listed(ledger):
    bank = ledger.account("assets:bank")
    assert [p.amount for p in bank.postings()] == [Money(-95000), Money(120000)]


def test_hidden_root():
    assert Account("expenses:office:coffee", "expense").root == "expenses"


@pytest.mark.parametrize("name", ["Assets", "assets::bank", "1bank", "assets:", ""])
def test_hidden_invalid_names(name):
    with pytest.raises(ValueError):
        Account(name, "asset")


def test_hidden_unknown_kind():
    with pytest.raises(ValueError):
        Account("assets:bank", "cash")


def test_hidden_add_posting_checks():
    acct = Account("assets:bank", "asset")
    with pytest.raises(TypeError):
        acct.add_posting(("assets:bank", Money(1)))
    with pytest.raises(ValueError):
        acct.add_posting(Posting("assets:cash", Money(1)))
    with pytest.raises(ValueError):
        acct.add_posting(Posting("assets:bank", Money(1, "EUR")))


# --- copied from tests/test_transactions.py

def test_hidden_balanced_transaction():
    txn = Transaction("2024-01-02", "  Coffee  ", [
        Posting("expenses:coffee", Money(450)),
        Posting("assets:cash", Money(-450)),
    ])
    assert txn.date == dt.date(2024, 1, 2)
    assert txn.description == "Coffee"
    assert txn.accounts() == ["assets:cash", "expenses:coffee"]


def test_hidden_unbalanced_transaction():
    with pytest.raises(UnbalancedTransaction, match="does not balance: 0.01 USD"):
        Transaction("2024-01-02", "Oops", [
            Posting("expenses:coffee", Money(451)),
            Posting("assets:cash", Money(-450)),
        ])


def test_hidden_needs_two_postings():
    with pytest.raises(ValueError):
        Transaction("2024-01-02", "Half", [Posting("assets:cash", Money(0))])


def test_hidden_unknown_account_changes_nothing(ledger):
    with pytest.raises(KeyError):
        ledger.record("2024-03-09", "Typo", [
            ("assets:bank", Money(-100)),
            ("expenses:rnet", Money(100)),
        ])
    assert ledger.balance("assets:bank") == Money(25000)
    assert len(ledger.transactions()) == 3


def test_hidden_transactions_sorted_by_date(ledger):
    assert [t.description for t in ledger.transactions()] == [
        "Invoice 1001",
        "Customer payment 1001",
        "Rent March",
    ]
    assert ledger.is_balanced()


# --- copied from tests/test_reports.py

def test_hidden_format_money():
    assert format_money(Money(123456)) == "1,234.56"
    assert format_money(Money(-5)) == "(0.05)"
    assert format_money(Money(-5), accounting=False) == "-0.05"


def test_hidden_truncate():
    assert truncate("short", 10) == "short"
    assert truncate("a much longer description", 10) == "a much ..."


def test_hidden_trial_balance_rows(ledger):
    rows = trial_balance(ledger)
    assert [(r.account, r.debit.cents, r.credit.cents) for r in rows] == [
        ("assets:bank", 25000, 0),
        ("expenses:rent", 95000, 0),
        ("income:sales", 0, 120000),
    ]


def test_hidden_render_trial_balance(ledger):
    assert render_trial_balance(ledger) == (
        "Trial balance: ACME (USD)\n"
        "\n"
        "Account           Debit    Credit\n"
        "-------------  --------  --------\n"
        "assets:bank      250.00\n"
        "expenses:rent    950.00\n"
        "income:sales             1,200.00\n"
        "TOTAL          1,200.00  1,200.00\n"
    )


def test_hidden_render_statement(ledger):
    assert render_statement(ledger, "assets:bank") == (
        "Statement: assets:bank (USD)\n"
        "\n"
        "Date        Description              Amount   Balance\n"
        "----------  ---------------------  --------  --------\n"
        "2024-03-03  Customer payment 1001  1,200.00  1,200.00\n"
        "2024-03-05  Rent March              -950.00    250.00\n"
    )


# --- copied from tests/test_importers.py

CSV = """date,description,amount
2024-03-10,  github   inc  sub ,-21.00
2024-03-11,Stripe payout,"1,480.25"
2024-03-12,Mystery charge,-3.99
2024-03-12,Bad row,twelve
"""

RULES = {"github": "expenses:software", "stripe": "assets:receivable"}


def test_hidden_import_from_string(ledger):
    result = import_bank_csv(ledger, CSV, "assets:bank", rules=RULES)
    assert result.imported == 3
    assert result.to_suspense == 1
    assert [line for line, _ in result.skipped] == [5]
    assert ledger.balance("expenses:software") == Money(2100)
    assert ledger.balance("equity:suspense") == Money(399)
    assert ledger.balance("assets:bank") == Money(25000 - 2100 + 148025 - 399)


def test_hidden_descriptions_are_normalised(ledger):
    import_bank_csv(ledger, CSV, "assets:bank", rules=RULES)
    descriptions = [t.description for t in ledger.transactions()][-3:]
    assert descriptions == ["GITHUB INC SUB", "STRIPE PAYOUT", "MYSTERY CHARGE"]


def test_hidden_import_from_file(ledger, tmp_path):
    path = tmp_path / "march.csv"
    path.write_text(CSV, encoding="utf-8")
    result = import_bank_csv(ledger, path, "assets:bank")
    assert result.imported == 3
    assert result.to_suspense == 3
