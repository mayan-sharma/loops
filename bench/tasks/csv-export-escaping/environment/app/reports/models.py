"""Plain data records the exports are built from."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class Customer:
    id: int
    name: str
    email: str
    country: str
    order_count: int
    total: Decimal
    last_order: date | None = None
    notes: str = ""


@dataclass
class OrderLine:
    sku: str
    description: str
    quantity: Decimal
    unit_price: Decimal

    @property
    def total(self) -> Decimal:
        return self.quantity * self.unit_price


@dataclass
class Order:
    id: str
    customer_name: str
    placed: date
    lines: list[OrderLine] = field(default_factory=list)
