"""Itemized bills with a tip."""

from decimal import ROUND_HALF_UP, Decimal

from .allocate import allocate, split_evenly
from .money import format_cents, to_cents


def split_bill(total, weights_by_name: dict) -> dict[str, str]:
    """Splits an amount by weight: {"ana": 2, "ben": 1} -> {"ana": "...", "ben": "..."}."""
    names = list(weights_by_name)
    parts = allocate(to_cents(total), [weights_by_name[n] for n in names])
    return {name: format_cents(part) for name, part in zip(names, parts)}


class Bill:
    def __init__(self, tip_percent=0):
        if Decimal(tip_percent) < 0:
            raise ValueError("tip_percent must not be negative")
        self.tip_percent = Decimal(tip_percent)
        self.items: list[tuple[str, int, list[str]]] = []

    def add_item(self, description: str, price, people: list[str]) -> None:
        """Adds an item, split evenly between `people` (in the order given)."""
        if not people:
            raise ValueError(f"{description}: nobody had it")
        if len(set(people)) != len(people):
            raise ValueError(f"{description}: a person is listed twice")
        cents = to_cents(price)
        if cents < 0:
            raise ValueError(f"{description}: price must not be negative")
        self.items.append((description, cents, list(people)))

    def people(self) -> list[str]:
        """Everyone on the bill, in the order they first appear."""
        seen: dict[str, None] = {}
        for _, _, people in self.items:
            for person in people:
                seen.setdefault(person)
        return list(seen)

    def subtotal_cents(self) -> int:
        return sum(cents for _, cents, _ in self.items)

    def tip_cents(self) -> int:
        tip = Decimal(self.subtotal_cents()) * self.tip_percent / 100
        return int(tip.quantize(Decimal(1), rounding=ROUND_HALF_UP))

    def total_cents(self) -> int:
        return self.subtotal_cents() + self.tip_cents()

    def item_shares(self) -> dict[str, int]:
        """What each person owes for items alone, in cents."""
        owed = {person: 0 for person in self.people()}
        for _, cents, people in self.items:
            for person, part in zip(people, split_evenly(cents, len(people))):
                owed[person] += part
        return owed

    def shares(self) -> dict[str, int]:
        """What each person owes including their part of the tip, in cents."""
        owed = self.item_shares()
        names = list(owed)
        if not names:
            return {}
        tip = self.tip_cents()
        if tip:
            weights = [owed[n] for n in names]
            if sum(weights) == 0:
                weights = [1] * len(names)
            for name, part in zip(names, allocate(tip, weights)):
                owed[name] += part
        return owed
