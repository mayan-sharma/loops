"""Domain objects: products, invoice lines and invoices."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation


def to_decimal(value) -> Decimal:
    """Convert user input (str, int, float or Decimal) to a Decimal.

    Floats go through ``str`` so that ``19.99`` becomes ``Decimal("19.99")``
    rather than its binary expansion.
    """
    if isinstance(value, bool):
        raise TypeError("booleans are not amounts")
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {value!r}") from exc


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    unit_price: Decimal

    def __post_init__(self) -> None:
        price = to_decimal(self.unit_price)
        if price < 0:
            raise ValueError(f"{self.sku}: unit price cannot be negative")
        object.__setattr__(self, "unit_price", price)


@dataclass(frozen=True)
class LineItem:
    product: Product
    quantity: int
    discount_pct: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        if not isinstance(self.quantity, int) or isinstance(self.quantity, bool):
            raise TypeError("quantity must be an int")
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")
        discount = to_decimal(self.discount_pct)
        if not Decimal("0") <= discount <= Decimal("100"):
            raise ValueError("discount_pct must be between 0 and 100")
        object.__setattr__(self, "discount_pct", discount)


@dataclass
class Invoice:
    number: str
    customer: str
    tax_rate_pct: Decimal = Decimal("0")
    lines: list[LineItem] = field(default_factory=list)

    def __post_init__(self) -> None:
        rate = to_decimal(self.tax_rate_pct)
        if rate < 0:
            raise ValueError("tax_rate_pct cannot be negative")
        self.tax_rate_pct = rate

    def add(self, product: Product, quantity: int, discount_pct=0) -> LineItem:
        """Append a line for ``quantity`` units of ``product`` and return it."""
        line = LineItem(product, quantity, to_decimal(discount_pct))
        self.lines.append(line)
        return line

    def remove_sku(self, sku: str) -> int:
        """Drop every line for ``sku``; return how many were removed."""
        before = len(self.lines)
        self.lines = [line for line in self.lines if line.product.sku != sku]
        return before - len(self.lines)
