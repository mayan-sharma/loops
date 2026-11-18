"""Balanced transactions made of postings."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from ledgerlite.money import Money


class UnbalancedTransaction(ValueError):
    """Raised when a transaction's postings do not sum to zero."""


@dataclass(frozen=True)
class Posting:
    account: str
    amount: Money
    memo: str = ""


class Transaction:
    """A dated entry whose postings sum to zero in every currency."""

    def __init__(self, date, description: str, postings) -> None:
        if isinstance(date, str):
            date = dt.date.fromisoformat(date)
        if not isinstance(date, dt.date):
            raise TypeError("date must be a datetime.date or an ISO date string")
        postings = tuple(postings)
        if len(postings) < 2:
            raise ValueError("a transaction needs at least two postings")
        sums: dict[str, int] = {}
        for posting in postings:
            cur = posting.amount.currency
            sums[cur] = sums.get(cur, 0) + posting.amount.cents
        off = {cur: cents for cur, cents in sums.items() if cents}
        if off:
            detail = ", ".join(str(Money(c, cur)) for cur, c in sorted(off.items()))
            raise UnbalancedTransaction(f"{description!r} does not balance: {detail}")
        self.date = date
        self.description = description.strip()
        self.postings = postings

    def __repr__(self) -> str:
        return (
            f"Transaction({self.date.isoformat()!r}, {self.description!r}, "
            f"{len(self.postings)} postings)"
        )

    def accounts(self) -> list[str]:
        return sorted({p.account for p in self.postings})

    def post_to(self, accounts: dict) -> None:
        """Add each posting to its account. All accounts are checked before any change."""
        # Imported here: accounts.py imports Posting from this module.
        from ledgerlite.accounts import Account

        targets = []
        for posting in self.postings:
            account = accounts.get(posting.account)
            if not isinstance(account, Account):
                raise KeyError(f"unknown account: {posting.account}")
            if posting.amount.currency != account.currency:
                raise ValueError(
                    f"{account.name} is a {account.currency} account, "
                    f"got {posting.amount.currency}"
                )
            targets.append((account, posting))
        for account, posting in targets:
            account.add_posting(posting)
