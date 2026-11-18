"""The Ledger facade."""

from __future__ import annotations

from ledgerlite.accounts import Account
from ledgerlite.money import Money
from ledgerlite.transactions import Posting, Transaction


class Ledger:
    def __init__(self, name: str) -> None:
        self.name = name
        self._accounts: dict[str, Account] = {}
        self._transactions: list[Transaction] = []

    def open_account(self, name: str, kind: str, currency: str = "USD") -> Account:
        if name in self._accounts:
            raise ValueError(f"account already open: {name}")
        account = Account(name, kind, currency)
        self._accounts[name] = account
        return account

    def account(self, name: str) -> Account:
        try:
            return self._accounts[name]
        except KeyError:
            raise KeyError(f"unknown account: {name}") from None

    def accounts(self) -> list[Account]:
        return [self._accounts[name] for name in sorted(self._accounts)]

    def transactions(self) -> list[Transaction]:
        """All transactions in date order (stable for the same date)."""
        return sorted(self._transactions, key=lambda t: t.date)

    def record(self, date, description: str, legs) -> Transaction:
        """Record a transaction from (account, Money) or (account, Money, memo) legs."""
        postings = [Posting(*leg) for leg in legs]
        txn = Transaction(date, description, postings)
        txn.post_to(self._accounts)
        self._transactions.append(txn)
        return txn

    def balance(self, name: str) -> Money:
        return self.account(name).balance()

    def is_balanced(self) -> bool:
        sums: dict[str, int] = {}
        for account in self._accounts.values():
            bal = account.balance()
            sums[bal.currency] = sums.get(bal.currency, 0) + bal.cents
        return all(v == 0 for v in sums.values())
