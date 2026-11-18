"""Extra checks that the public behaviour is unchanged by the fix."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

MODULES = [
    "ledgerlite",
    "ledgerlite.money",
    "ledgerlite.accounts",
    "ledgerlite.transactions",
    "ledgerlite.ledger",
    "ledgerlite.reports",
    "ledgerlite.reports.formatting",
    "ledgerlite.reports.statement",
    "ledgerlite.reports.trial_balance",
    "ledgerlite.importers",
    "ledgerlite.importers.csv_bank",
]


@pytest.mark.parametrize("module", MODULES)
def test_hidden_each_module_imports_first(module):
    """Every module can be the first thing a fresh interpreter imports."""
    proc = subprocess.run(
        [sys.executable, "-c", f"import {module}"],
        cwd=Path.cwd(),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(Path.cwd())},
    )
    assert proc.returncode == 0, proc.stderr


def test_hidden_public_names_are_the_same_objects():
    import ledgerlite
    from ledgerlite import accounts, ledger, money, transactions

    assert ledgerlite.Money is money.Money
    assert ledgerlite.Account is accounts.Account
    assert ledgerlite.Posting is transactions.Posting
    assert ledgerlite.Transaction is transactions.Transaction
    assert ledgerlite.UnbalancedTransaction is transactions.UnbalancedTransaction
    assert ledgerlite.Ledger is ledger.Ledger
    assert issubclass(ledgerlite.UnbalancedTransaction, ValueError)
    assert sorted(ledgerlite.__all__) == [
        "Account", "Ledger", "Money", "Posting", "Transaction", "UnbalancedTransaction",
    ]


def build():
    from ledgerlite import Ledger, Money

    led = Ledger("Studio")
    led.open_account("assets:bank", kind="asset")
    led.open_account("assets:bank-eur", kind="asset", currency="EUR")
    led.open_account("equity:opening", kind="equity")
    led.open_account("equity:opening-eur", kind="equity", currency="EUR")
    led.open_account("expenses:hosting", kind="expense")
    led.open_account("equity:suspense", kind="equity")
    led.record("2024-04-01", "Opening balance", [
        ("assets:bank", Money.parse("5,000.00")),
        ("equity:opening", Money.parse("(5,000.00)")),
    ])
    led.record("2024-04-01", "Opening balance EUR", [
        ("assets:bank-eur", Money.parse("300", "EUR")),
        ("equity:opening-eur", Money.parse("-300", "EUR")),
    ])
    led.record("2024-04-02", "Hosting", [
        ("expenses:hosting", Money.parse("49.99"), "Hetzner dedicated server April invoice"),
        ("assets:bank", Money.parse("-49.99")),
    ])
    return led


def test_hidden_statement_uses_memo_and_truncates():
    from ledgerlite.reports import render_statement, statement_lines

    led = build()
    assert statement_lines(led, "expenses:hosting") == [
        ("2024-04-02", "Hetzner dedicated server April invoice", 4999, 4999),
    ]
    assert render_statement(led, "assets:bank") == (
        "Statement: assets:bank (USD)\n"
        "\n"
        "Date        Description        Amount   Balance\n"
        "----------  ---------------  --------  --------\n"
        "2024-04-01  Opening balance  5,000.00  5,000.00\n"
        "2024-04-02  Hosting            -49.99  4,950.01\n"
    )
    text = render_statement(led, "expenses:hosting")
    assert "Hetzner dedicated server ..." in text


def test_hidden_trial_balance_per_currency():
    from ledgerlite.reports import render_trial_balance, trial_balance

    led = build()
    assert [r.account for r in trial_balance(led, "EUR")] == ["assets:bank-eur", "equity:opening-eur"]
    assert render_trial_balance(led, "EUR") == (
        "Trial balance: Studio (EUR)\n"
        "\n"
        "Account              Debit  Credit\n"
        "------------------  ------  ------\n"
        "assets:bank-eur     300.00\n"
        "equity:opening-eur          300.00\n"
        "TOTAL               300.00  300.00\n"
    )
    assert led.is_balanced()


def test_hidden_format_helpers():
    from ledgerlite import Money
    from ledgerlite.reports.formatting import format_money, squash_whitespace, table, truncate

    assert format_money(Money(-123456789)) == "(1,234,567.89)"
    assert squash_whitespace("  a \t b\n c ") == "a b c"
    assert truncate("abcdef", 3) == "abc"
    assert table(["a", "b"], [["x", "1"], ["yy", "22"]], "lr") == "a    b\n--  --\nx    1\nyy  22"


def test_hidden_import_skips_bad_rows_and_keeps_good_ones():
    from ledgerlite import Money
    from ledgerlite.importers import import_bank_csv

    led = build()
    csv_text = (
        "date,description,amount\n"
        "2024-04-03,AWS   EMEA,-12.40\n"
        "2024-04-03,Refund,0.00\n"
        "2024-04-04,Coffee,-4.50\n"
        "2024-13-01,Bad date,-1.00\n"
    )
    result = import_bank_csv(
        led, csv_text, "assets:bank",
        rules={"aws": "expenses:hosting", "coffee": "expenses:coffee"},
    )
    assert result.imported == 1
    assert [line for line, _ in result.skipped] == [3, 4, 5]
    assert "zero amount" in result.skipped[0][1]
    assert led.balance("expenses:hosting") == Money(4999 + 1240)
    assert led.balance("assets:bank") == Money(500000 - 4999 - 1240)
    assert [t.description for t in led.transactions()][-1] == "AWS EMEA"


def test_hidden_import_missing_columns():
    from ledgerlite.importers import import_bank_csv

    with pytest.raises(ValueError, match="missing columns: amount"):
        import_bank_csv(build(), "date,description\n2024-04-03,x\n", "assets:bank")


def test_hidden_currency_mismatch_is_rejected_before_posting():
    from ledgerlite import Money

    led = build()
    with pytest.raises(ValueError):
        led.record("2024-04-05", "Wrong currency", [
            ("assets:bank", Money(100, "EUR")),
            ("equity:suspense", Money(-100, "EUR")),
        ])
    assert led.balance("assets:bank") == Money(500000 - 4999)
    assert led.account("equity:suspense").postings() == ()
