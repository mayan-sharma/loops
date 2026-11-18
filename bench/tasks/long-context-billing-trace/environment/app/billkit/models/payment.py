from dataclasses import dataclass

from ..dates import parse_date
from ..errors import ValidationError


@dataclass(frozen=True)
class Payment:
    """Money received from a customer (bank transfer, card)."""

    customer: str
    date: object
    amount_cents: int
    reference: str = ""

    @classmethod
    def from_dict(cls, data):
        amount = data.get("amount_cents")
        if not isinstance(amount, int) or amount <= 0:
            raise ValidationError(f"payment for {data.get('customer')}: amount_cents must be a positive integer")
        return cls(customer=data["customer"], date=parse_date(data["date"]), amount_cents=amount,
                   reference=data.get("reference", ""))
