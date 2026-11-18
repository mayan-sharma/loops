"""Spending categories."""

from __future__ import annotations

import re
from dataclasses import dataclass

from spendwise.utils.errors import ValidationError

_ID = re.compile(r"^[a-z][a-z0-9-]*$")


@dataclass(frozen=True)
class Category:
    """A category such as ``groceries`` with a display name and optional budget."""

    id: str
    name: str
    monthly_budget_cents: int | None = None

    def __post_init__(self) -> None:
        if not _ID.match(self.id):
            raise ValidationError(f"invalid category id '{self.id}'")
        if self.monthly_budget_cents is not None and self.monthly_budget_cents < 0:
            raise ValidationError(f"budget for '{self.id}' must not be negative")

    @property
    def has_budget(self) -> bool:
        return self.monthly_budget_cents is not None

    @classmethod
    def from_dict(cls, data: dict) -> "Category":
        try:
            budget = data.get("monthly_budget_cents")
            return cls(
                id=str(data["id"]),
                name=str(data.get("name") or data["id"].title()),
                monthly_budget_cents=None if budget is None else int(budget),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationError(f"malformed category record {data!r}: {exc}") from None

    def to_dict(self) -> dict:
        data = {"id": self.id, "name": self.name}
        if self.monthly_budget_cents is not None:
            data["monthly_budget_cents"] = self.monthly_budget_cents
        return data


UNCATEGORIZED = Category("uncategorized", "Uncategorized")
