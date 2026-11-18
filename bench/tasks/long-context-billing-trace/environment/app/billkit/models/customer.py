from dataclasses import dataclass

from ..errors import ValidationError

TIERS = ("none", "silver", "gold", "platinum")


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    country: str
    tier: str = "none"
    tax_exempt: bool = False
    email: str = ""

    @property
    def has_tier(self):
        return self.tier != "none"

    @classmethod
    def from_dict(cls, data):
        tier = data.get("tier", "none") or "none"
        if tier not in TIERS:
            raise ValidationError(f"customer {data.get('id')}: unknown tier {tier!r}")
        country = str(data.get("country", "")).upper()
        if len(country) != 2:
            raise ValidationError(f"customer {data.get('id')}: country must be a 2-letter code")
        return cls(
            id=data["id"],
            name=data["name"],
            country=country,
            tier=tier,
            tax_exempt=bool(data.get("tax_exempt", False)),
            email=data.get("email", ""),
        )

    def to_dict(self):
        return {"id": self.id, "name": self.name, "country": self.country, "tier": self.tier,
                "tax_exempt": self.tax_exempt, "email": self.email}
