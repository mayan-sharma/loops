"""How many units of one item sit at one location.

``stock.json`` holds one row per (sku, location) with a positive quantity, as
:meth:`StockLevel.to_dict` returns it::

    {"sku": "BOLT-M8", "location": "A-01", "quantity": 340}

A row whose quantity drops to 0 is removed, so "no row" and "quantity 0" mean the same.
"""

from __future__ import annotations

from dataclasses import dataclass


def stock_key(sku: str, location: str) -> str:
    """``BOLT-M8@A-01``: how a stock level is named in messages and reports."""
    return f"{sku}@{location}"


@dataclass(frozen=True)
class StockLevel:
    sku: str
    location: str
    quantity: int

    @property
    def key(self) -> str:
        return stock_key(self.sku, self.location)

    def to_dict(self) -> dict:
        return {"sku": self.sku, "location": self.location, "quantity": self.quantity}

    @classmethod
    def from_dict(cls, data: dict) -> "StockLevel":
        return cls(sku=data["sku"], location=data["location"], quantity=int(data["quantity"]))
