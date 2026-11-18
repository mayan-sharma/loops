import pytest

from ledgerlite import Ledger, Money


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
