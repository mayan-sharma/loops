"""The Expense record."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field, replace

from spendwise.utils.errors import ValidationError

MAX_MERCHANT_LENGTH = 60
MAX_NOTE_LENGTH = 200


@dataclass(frozen=True)
class Expense:
    """One spending (or refund, when the amount is negative) in USD cents."""

    id: int
    date: dt.date
    amount_cents: int
    category: str
    merchant: str
    note: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.amount_cents, int) or isinstance(self.amount_cents, bool):
            raise ValidationError("amount_cents must be an integer")
        if self.amount_cents == 0:
            raise ValidationError("amount must not be zero")
        if not self.category:
            raise ValidationError("category is required")
        if not self.merchant.strip():
            raise ValidationError("merchant is required")
        if len(self.merchant) > MAX_MERCHANT_LENGTH:
            raise ValidationError(f"merchant is longer than {MAX_MERCHANT_LENGTH} characters")
        if len(self.note) > MAX_NOTE_LENGTH:
            raise ValidationError(f"note is longer than {MAX_NOTE_LENGTH} characters")

    @property
    def is_refund(self) -> bool:
        return self.amount_cents < 0

    @property
    def month(self) -> str:
        return f"{self.date.year:04d}-{self.date.month:02d}"

    def with_id(self, new_id: int) -> "Expense":
        return replace(self, id=new_id)

    def has_tag(self, tag: str) -> bool:
        return tag.lower() in (t.lower() for t in self.tags)

    @classmethod
    def from_dict(cls, data: dict) -> "Expense":
        try:
            return cls(
                id=int(data["id"]),
                date=dt.date.fromisoformat(data["date"]),
                amount_cents=int(data["amount_cents"]),
                category=str(data["category"]),
                merchant=str(data["merchant"]),
                note=str(data.get("note", "")),
                tags=tuple(str(t) for t in data.get("tags", [])),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationError(f"malformed expense record {data!r}: {exc}") from None

    def to_dict(self) -> dict:
        data = {
            "id": self.id,
            "date": self.date.isoformat(),
            "amount_cents": self.amount_cents,
            "category": self.category,
            "merchant": self.merchant,
        }
        if self.note:
            data["note"] = self.note
        if self.tags:
            data["tags"] = list(self.tags)
        return data
