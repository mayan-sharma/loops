from dataclasses import dataclass, field

from ..dates import parse_date
from ..errors import ValidationError


@dataclass(frozen=True)
class PlanChange:
    """From ``date`` on (inclusive) the subscription is on ``plan`` with ``seats``."""

    date: object
    plan: str
    seats: int


@dataclass(frozen=True)
class Subscription:
    id: str
    customer: str
    plan: str
    seats: int
    start: object
    end: object = None  # last day of service (inclusive), None while active
    coupon: str = ""
    changes: tuple = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, data):
        seats = int(data.get("seats", 1))
        if seats < 1:
            raise ValidationError(f"subscription {data.get('id')}: seats must be at least 1")
        start = parse_date(data["start"])
        end = parse_date(data["end"]) if data.get("end") else None
        if end is not None and end < start:
            raise ValidationError(f"subscription {data.get('id')}: ends before it starts")
        plan, current_seats = data["plan"], seats
        changes = []
        for raw in sorted(data.get("changes", []), key=lambda c: c["date"]):
            plan = raw.get("plan", plan)
            current_seats = int(raw.get("seats", current_seats))
            changes.append(PlanChange(date=parse_date(raw["date"]), plan=plan, seats=current_seats))
        return cls(
            id=data["id"],
            customer=data["customer"],
            plan=data["plan"],
            seats=seats,
            start=start,
            end=end,
            coupon=data.get("coupon", "") or "",
            changes=tuple(changes),
        )

    def state_on(self, day):
        """``(plan code, seats)`` in effect on ``day`` (ignores start/end)."""
        plan, seats = self.plan, self.seats
        for change in self.changes:
            if change.date <= day:
                plan, seats = change.plan, change.seats
        return plan, seats

    def active_on(self, day):
        return self.start <= day and (self.end is None or day <= self.end)
