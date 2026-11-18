from dataclasses import dataclass

from ..dates import parse_date
from ..errors import ValidationError

KINDS = ("percent", "amount")


@dataclass(frozen=True)
class Coupon:
    """``percent``: ``value`` % off; ``amount``: ``value`` cents off. Valid for billing
    months that start on or before ``expires`` (no expiry when None)."""

    code: str
    kind: str
    value: object
    expires: object = None

    @classmethod
    def from_dict(cls, data):
        kind = data.get("kind")
        if kind not in KINDS:
            raise ValidationError(f"coupon {data.get('code')}: kind must be percent or amount")
        value = data.get("value")
        if kind == "amount" and (not isinstance(value, int) or value < 0):
            raise ValidationError(f"coupon {data.get('code')}: amount coupons need a whole number of cents")
        if kind == "percent" and not (0 < float(value) <= 100):
            raise ValidationError(f"coupon {data.get('code')}: percent must be between 0 and 100")
        expires = parse_date(data["expires"]) if data.get("expires") else None
        return cls(code=data["code"], kind=kind, value=value, expires=expires)

    def valid_for(self, month_start):
        return self.expires is None or month_start <= self.expires

    def describe(self):
        from ..money import format_amount, format_percent

        if self.kind == "percent":
            return f"coupon {self.code} ({format_percent(self.value)})"
        return f"coupon {self.code} ({format_amount(self.value)} off)"
