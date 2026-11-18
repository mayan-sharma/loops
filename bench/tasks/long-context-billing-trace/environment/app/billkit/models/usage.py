from dataclasses import dataclass

from ..dates import parse_date
from ..errors import ValidationError


@dataclass(frozen=True)
class UsageRecord:
    """API calls a customer made on one day."""

    customer: str
    date: object
    calls: int

    @classmethod
    def from_dict(cls, data):
        calls = data.get("calls")
        if not isinstance(calls, int) or calls < 0:
            raise ValidationError(f"usage for {data.get('customer')}: calls must be a non-negative integer")
        return cls(customer=data["customer"], date=parse_date(data["date"]), calls=calls)
