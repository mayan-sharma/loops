"""A storage location: a shelf, bin, pallet space or dock door.

Stored in ``locations.json`` as :meth:`Location.to_dict` returns it::

    {"code": "A-01", "name": "Aisle A, shelf 1", "kind": "shelf", "capacity": 500}

``capacity`` is the most units (of all items together) the location may hold, or null
for no limit.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Location:
    code: str
    name: str
    kind: str = "shelf"
    capacity: int | None = None

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "kind": self.kind,
            "capacity": self.capacity,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Location":
        capacity = data.get("capacity")
        return cls(
            code=data["code"],
            name=data["name"],
            kind=data.get("kind", "shelf"),
            capacity=None if capacity is None else int(capacity),
        )

    def room_for(self, units_on_hand: int) -> int | None:
        """How many more units fit, or None if there is no limit."""
        if self.capacity is None:
            return None
        return max(self.capacity - units_on_hand, 0)

    def with_changes(self, **changes) -> "Location":
        return replace(self, **changes)
