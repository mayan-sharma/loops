from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from shelfmate.errors import StorageError
from shelfmate.utils.dates import days_between, parse_date, parse_optional_date


@dataclass
class Loan:
    """One copy of a book lent to one member.

    A loan is *active* until it has a ``returned_on`` date. ``fine_cents`` is the late
    fee charged when it was returned (0 for a return on time).
    """

    id: int
    isbn: str
    member_id: int
    lent_on: dt.date
    due: dt.date
    renewals: int = 0
    returned_on: dt.date | None = None
    fine_cents: int = 0

    @property
    def is_active(self) -> bool:
        return self.returned_on is None

    def is_overdue(self, today: dt.date) -> bool:
        return self.is_active and today > self.due

    def days_overdue(self, today: dt.date) -> int:
        return max(0, days_between(self.due, today)) if self.is_active else 0

    def to_dict(self) -> dict:
        data = {
            "id": self.id,
            "isbn": self.isbn,
            "member_id": self.member_id,
            "lent_on": self.lent_on.isoformat(),
            "due": self.due.isoformat(),
            "renewals": self.renewals,
        }
        if self.returned_on is not None:
            data["returned_on"] = self.returned_on.isoformat()
            data["fine_cents"] = self.fine_cents
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Loan":
        try:
            return cls(
                id=int(data["id"]),
                isbn=str(data["isbn"]),
                member_id=int(data["member_id"]),
                lent_on=parse_date(data["lent_on"]),
                due=parse_date(data["due"]),
                renewals=int(data.get("renewals", 0)),
                returned_on=parse_optional_date(data.get("returned_on")),
                fine_cents=int(data.get("fine_cents", 0)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"malformed loan record: {data!r}") from exc
