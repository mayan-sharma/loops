"""Accounts and the rules for account kinds."""

from __future__ import annotations

import re

from ledgerlite.money import Money, total
from ledgerlite.transactions import Posting

# The sign of an account kind's normal balance: debit-normal kinds are +1.
KINDS = {"asset": 1, "expense": 1, "liability": -1, "equity": -1, "income": -1}

_NAME = re.compile(r"^[a-z][a-z0-9_-]*(?::[a-z0-9][a-z0-9_-]*)*$")


class Account:
    """A named account that accumulates postings."""

    def __init__(self, name: str, kind: str, currency: str = "USD") -> None:
        if not _NAME.match(name):
            raise ValueError(f"invalid account name: {name!r}")
        if kind not in KINDS:
            raise ValueError(f"unknown account kind: {kind!r}")
        self.name = name
        self.kind = kind
        self.currency = currency
        self._postings: list[Posting] = []

    def __repr__(self) -> str:
        return f"Account({self.name!r}, {self.kind!r}, {self.currency!r})"

    @property
    def root(self) -> str:
        """The top-level group, e.g. "assets" for "assets:bank"."""
        return self.name.split(":", 1)[0]

    def add_posting(self, posting: Posting) -> None:
        if not isinstance(posting, Posting):
            raise TypeError("add_posting() expects a Posting")
        if posting.account != self.name:
            raise ValueError(f"posting for {posting.account!r} added to {self.name!r}")
        if posting.amount.currency != self.currency:
            raise ValueError(
                f"{self.name} is a {self.currency} account, got {posting.amount.currency}"
            )
        self._postings.append(posting)

    def postings(self) -> tuple[Posting, ...]:
        return tuple(self._postings)

    def balance(self) -> Money:
        """Signed balance: debits positive, credits negative."""
        return total((p.amount for p in self._postings), self.currency)

    def normal_balance(self) -> Money:
        """Balance expressed in the account's normal direction (usually positive)."""
        return self.balance() * KINDS[self.kind]
