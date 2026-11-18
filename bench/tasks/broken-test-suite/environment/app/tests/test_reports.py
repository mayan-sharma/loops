from ledgerlite import Money
from ledgerlite.reports import render_statement, render_trial_balance, trial_balance
from ledgerlite.reports.formatting import format_money, truncate


def test_format_money():
    assert format_money(Money(123456)) == "1,234.56"
    assert format_money(Money(-5)) == "(0.05)"
    assert format_money(Money(-5), accounting=False) == "-0.05"


def test_truncate():
    assert truncate("short", 10) == "short"
    assert truncate("a much longer description", 10) == "a much ..."


def test_trial_balance_rows(ledger):
    rows = trial_balance(ledger)
    assert [(r.account, r.debit.cents, r.credit.cents) for r in rows] == [
        ("assets:bank", 25000, 0),
        ("expenses:rent", 95000, 0),
        ("income:sales", 0, 120000),
    ]


def test_render_trial_balance(ledger):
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


def test_render_statement(ledger):
    assert render_statement(ledger, "assets:bank") == (
        "Statement: assets:bank (USD)\n"
        "\n"
        "Date        Description              Amount   Balance\n"
        "----------  ---------------------  --------  --------\n"
        "2024-03-03  Customer payment 1001  1,200.00  1,200.00\n"
        "2024-03-05  Rent March              -950.00    250.00\n"
    )
