"""Stock held back for a customer order until it is picked.

Stored in ``reservations.json`` as :meth:`Reservation.to_dict` returns it::

    {"id": 3, "order": "SO-1042", "sku": "BOLT-M8", "quantity": 50,
     "created_at": "2024-05-02T10:00:00Z"}

Reservations are per item, not per location: the pickers decide where to take it from.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Reservation:
    id: int
    order: str
    sku: str
    quantity: int
    created_at: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order": self.order,
            "sku": self.sku,
            "quantity": self.quantity,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Reservation":
        return cls(
            id=int(data["id"]),
            order=data["order"],
            sku=data["sku"],
            quantity=int(data["quantity"]),
            created_at=data.get("created_at", ""),
        )
