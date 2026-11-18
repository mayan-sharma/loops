from __future__ import annotations

from dataclasses import dataclass, field

from .money import parse_amount


@dataclass(frozen=True)
class LineItem:
    description: str
    quantity: int
    unit_price: int          # cents; negative for discounts
    category: str = "general"

    @property
    def net(self) -> int:
        """Line amount before tax, in cents."""
        return self.quantity * self.unit_price


@dataclass
class Invoice:
    number: str
    region: str               # tax region code, e.g. "DE" or "US-OR"
    lines: list[LineItem] = field(default_factory=list)

    @property
    def subtotal(self) -> int:
        return sum(line.net for line in self.lines)


def invoice_from_dict(data: dict) -> Invoice:
    """Builds an invoice from the JSON the billing service posts.

    ``{"number": "INV-1", "region": "DE", "lines": [{"description": "Widget",
    "quantity": 2, "unit_price": "12.50", "category": "general"}]}``; ``quantity`` defaults
    to 1 and ``category`` to ``"general"``.
    """
    lines = []
    for raw in data.get("lines", []):
        quantity = raw.get("quantity", 1)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError(f"bad quantity: {quantity!r}")
        lines.append(LineItem(raw["description"], quantity, parse_amount(str(raw["unit_price"])),
                              raw.get("category", "general")))
    return Invoice(data["number"], data["region"], lines)
