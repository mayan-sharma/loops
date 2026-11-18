"""Fixed-point money amounts."""

from __future__ import annotations

import re
from dataclasses import dataclass

_AMOUNT = re.compile(r"^([+-])?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$")


@dataclass(frozen=True, order=True)
class Money:
    """An amount of money stored as integer minor units (cents)."""

    cents: int
    currency: str = "USD"

    @classmethod
    def parse(cls, text: str, currency: str = "USD") -> "Money":
        """Parse "1234.5", "-12", "1,234.50" or "(12.00)" (accounting negative)."""
        raw = text.strip()
        negative = False
        if raw.startswith("(") and raw.endswith(")"):
            negative = True
            raw = raw[1:-1].strip()
        match = _AMOUNT.match(raw)
        if not match:
            raise ValueError(f"not an amount: {text!r}")
        sign, whole, frac = match.groups()
        cents = int(whole.replace(",", "")) * 100 + int((frac or "0").ljust(2, "0"))
        if sign == "-":
            negative = not negative
        return cls(-cents if negative else cents, currency)

    @classmethod
    def zero(cls, currency: str = "USD") -> "Money":
        return cls(0, currency)

    def _check(self, other: "Money") -> None:
        if not isinstance(other, Money):
            raise TypeError(f"cannot combine Money with {type(other).__name__}")
        if other.currency != self.currency:
            raise ValueError(f"currency mismatch: {self.currency} vs {other.currency}")

    def __add__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.cents + other.cents, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.cents - other.cents, self.currency)

    def __neg__(self) -> "Money":
        return Money(-self.cents, self.currency)

    def __mul__(self, factor: int) -> "Money":
        if not isinstance(factor, int):
            raise TypeError("Money can only be multiplied by an int")
        return Money(self.cents * factor, self.currency)

    def is_zero(self) -> bool:
        return self.cents == 0

    def amount_str(self) -> str:
        sign = "-" if self.cents < 0 else ""
        whole, frac = divmod(abs(self.cents), 100)
        return f"{sign}{whole}.{frac:02d}"

    def __str__(self) -> str:
        return f"{self.amount_str()} {self.currency}"


def total(amounts, currency: str = "USD") -> Money:
    """Sum an iterable of Money values (all in `currency`)."""
    result = Money.zero(currency)
    for amount in amounts:
        result = result + amount
    return result
