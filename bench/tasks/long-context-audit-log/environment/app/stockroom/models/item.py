"""An item (a SKU) in the catalogue.

Stored in ``items.json`` exactly as :meth:`Item.to_dict` returns it::

    {"sku": "BOLT-M8", "name": "Hex bolt M8x40", "category": "fasteners", "unit": "ea",
     "unit_cost": 0.12, "reorder_level": 200,
     "created_at": "2024-04-02T08:00:00Z", "updated_at": "2024-04-02T08:00:00Z"}

``unit_cost`` is always a float, ``reorder_level`` an int, ``category`` may be null.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

# The fields a user can change with `item update` or an import.
EDITABLE_FIELDS = ("name", "category", "unit", "unit_cost", "reorder_level")


@dataclass(frozen=True)
class Item:
    sku: str
    name: str
    unit_cost: float
    category: str | None = None
    unit: str = "ea"
    reorder_level: int = 0
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "unit": self.unit,
            "unit_cost": float(self.unit_cost),
            "reorder_level": int(self.reorder_level),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Item":
        return cls(
            sku=data["sku"],
            name=data["name"],
            unit_cost=float(data["unit_cost"]),
            category=data.get("category"),
            unit=data.get("unit", "ea"),
            reorder_level=int(data.get("reorder_level", 0)),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )

    def editable(self) -> dict:
        return {name: getattr(self, name) for name in EDITABLE_FIELDS}

    def with_changes(self, changes: dict, updated_at: str) -> "Item":
        return replace(self, **changes, updated_at=updated_at)

    def differs(self, changes: dict) -> bool:
        """True if applying ``changes`` would change any field."""
        return any(getattr(self, name) != value for name, value in changes.items())

    def value(self, quantity: int) -> float:
        return round(self.unit_cost * quantity, 2)
