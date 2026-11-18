"""Account statements with a running balance."""

from __future__ import annotations

from ledgerlite.reports.formatting import format_money, table, truncate
from ledgerlite.money import Money

DESCRIPTION_WIDTH = 28


def statement_lines(ledger, account_name: str) -> list[tuple[str, str, int, int]]:
    """(date, description, amount_cents, running_cents) for each posting, in date order."""
    account = ledger.account(account_name)
    lines = []
    running = 0
    for txn in ledger.transactions():
        for posting in txn.postings:
            if posting.account != account.name:
                continue
            running += posting.amount.cents
            text = posting.memo or txn.description
            lines.append((txn.date.isoformat(), text, posting.amount.cents, running))
    return lines


def render_statement(ledger, account_name: str) -> str:
    account = ledger.account(account_name)
    rows = []
    for date, text, cents, running in statement_lines(ledger, account_name):
        rows.append([
            date,
            truncate(text, DESCRIPTION_WIDTH),
            format_money(Money(cents, account.currency), accounting=False),
            format_money(Money(running, account.currency), accounting=False),
        ])
    title = f"Statement: {account.name} ({account.currency})"
    return title + "\n\n" + table(["Date", "Description", "Amount", "Balance"], rows, "llrr") + "\n"
