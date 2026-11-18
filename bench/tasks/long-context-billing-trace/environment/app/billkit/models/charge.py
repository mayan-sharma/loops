from dataclasses import dataclass

from ..dates import parse_date
from ..errors import ValidationError


@dataclass(frozen=True)
class OneOffCharge:
    """A non-recurring charge (setup fee, training, ...). Never discounted."""

    customer: str
    date: object
    description: str
    amount_cents: int

    @classmethod
    def from_dict(cls, data):
        amount = data.get("amount_cents")
        if not isinstance(amount, int):
            raise ValidationError(f"charge for {data.get('customer')}: amount_cents must be an integer")
        return cls(customer=data["customer"], date=parse_date(data["date"]),
                   description=data.get("description", "One-off charge"), amount_cents=amount)
