"""Trial balance: every account's balance split into debit and credit columns."""

from __future__ import annotations

from dataclasses import dataclass

from ledgerlite.money import Money
from ledgerlite.reports.formatting import format_money, table


@dataclass(frozen=True)
class TrialBalanceRow:
    account: str
    debit: Money
    credit: Money


def trial_balance(ledger, currency: str = "USD") -> list[TrialBalanceRow]:
    """One row per account in `currency` with a non-zero balance, sorted by name."""
    rows = []
    for account in ledger.accounts():
        if account.currency != currency:
            continue
        bal = account.balance()
        if bal.is_zero():
            continue
        if bal.cents > 0:
            rows.append(TrialBalanceRow(account.name, bal, Money.zero(currency)))
        else:
            rows.append(TrialBalanceRow(account.name, Money.zero(currency), -bal))
    return rows


def render_trial_balance(ledger, currency: str = "USD") -> str:
    rows = trial_balance(ledger, currency)
    debit = sum(r.debit.cents for r in rows)
    credit = sum(r.credit.cents for r in rows)
    body = [
        [r.account, format_money(r.debit) if r.debit.cents else "", format_money(r.credit) if r.credit.cents else ""]
        for r in rows
    ]
    body.append(["TOTAL", format_money(Money(debit, currency)), format_money(Money(credit, currency))])
    title = f"Trial balance: {ledger.name} ({currency})"
    return title + "\n\n" + table(["Account", "Debit", "Credit"], body, "lrr") + "\n"
