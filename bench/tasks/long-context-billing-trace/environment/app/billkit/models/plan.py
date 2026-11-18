from dataclasses import dataclass

from ..errors import ValidationError


@dataclass(frozen=True)
class Plan:
    """A subscription plan. ``price_cents`` is per seat per month."""

    code: str
    name: str
    price_cents: int
    included_calls: int = 0
    overage_per_1000_cents: int = 0

    @classmethod
    def from_dict(cls, data):
        price = data.get("price_cents")
        if not isinstance(price, int) or price < 0:
            raise ValidationError(f"plan {data.get('code')}: price_cents must be a non-negative integer")
        return cls(
            code=data["code"],
            name=data["name"],
            price_cents=price,
            included_calls=int(data.get("included_calls", 0)),
            overage_per_1000_cents=int(data.get("overage_per_1000_cents", 0)),
        )
