"""Creating, changing and deleting storage locations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from stockroom.errors import ConflictError, StockError, ValidationError
from stockroom.models import Location
from stockroom.validators import check_capacity_change, clean_location, normalize_code
from stockroom.validators.location_rules import clean_capacity
from stockroom.validators.fields import require_text

if TYPE_CHECKING:
    from stockroom.context import AppContext


class LocationService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def get(self, code: str) -> Location:
        return self.ctx.locations.require(normalize_code(code, "location code"))

    def list(self) -> list[Location]:
        return self.ctx.locations.all()

    def occupancy(self, code: str) -> int:
        return self.ctx.stock.total_at_location(code)

    def create(self, code: str, name: str, kind: str | None = None, capacity=None) -> Location:
        code = normalize_code(code, "location code")
        fields = clean_location(name, kind or self.ctx.settings.default_location_kind, capacity)
        if self.ctx.locations.get(code) is not None:
            raise ConflictError(f"location {code!r} already exists")
        location = Location(code=code, **fields)
        self.ctx.locations.add(location)
        self.ctx.record("location.create", "location", location.code, None, location.to_dict())
        return location

    def update(self, code: str, name: str | None = None, capacity=None,
               clear_capacity: bool = False) -> tuple[Location, bool]:
        """Rename a location or change its capacity. Returns (location, changed)."""
        if name is None and capacity is None and not clear_capacity:
            raise ValidationError("nothing to change (give --name, --capacity or --no-capacity)")
        if capacity is not None and clear_capacity:
            raise ValidationError("--capacity and --no-capacity cannot be combined")
        location = self.get(code)
        changes = {}
        if name is not None:
            changes["name"] = require_text(name, "location name", max_length=60)
        if clear_capacity:
            changes["capacity"] = None
        elif capacity is not None:
            changes["capacity"] = clean_capacity(capacity)
            check_capacity_change(location, changes["capacity"], self.occupancy(location.code))
        updated = location.with_changes(**changes)
        if updated == location:
            return location, False
        self.ctx.locations.save(updated)
        self.ctx.record("location.update", "location", location.code, location.to_dict(),
                        updated.to_dict())
        return updated, True

    def delete(self, code: str) -> Location:
        """Remove a location; it must be empty."""
        location = self.get(code)
        units = self.occupancy(location.code)
        if units:
            raise StockError(f"location {location.code} is not empty ({units} units)")
        self.ctx.locations.delete(location.code)
        self.ctx.record("location.delete", "location", location.code, location.to_dict(), None)
        return location
