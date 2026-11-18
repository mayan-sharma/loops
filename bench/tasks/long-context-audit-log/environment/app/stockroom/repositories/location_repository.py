"""Locations in ``locations.json``, kept sorted by code."""

from __future__ import annotations

from stockroom.errors import ConflictError, NotFoundError
from stockroom.models import Location
from stockroom.repositories.json_store import JsonStore


class LocationRepository:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def all(self) -> list[Location]:
        return sorted((Location.from_dict(r) for r in self.store.load()), key=lambda l: l.code)

    def get(self, code: str) -> Location | None:
        for location in self.all():
            if location.code == code:
                return location
        return None

    def require(self, code: str) -> Location:
        location = self.get(code)
        if location is None:
            raise NotFoundError(f"no location {code!r}")
        return location

    def add(self, location: Location) -> None:
        locations = self.all()
        if any(existing.code == location.code for existing in locations):
            raise ConflictError(f"location {location.code!r} already exists")
        self._write([*locations, location])

    def save(self, location: Location) -> None:
        locations = [l for l in self.all() if l.code != location.code]
        self._write([*locations, location])

    def delete(self, code: str) -> None:
        locations = self.all()
        remaining = [l for l in locations if l.code != code]
        if len(remaining) == len(locations):
            raise NotFoundError(f"no location {code!r}")
        self._write(remaining)

    def _write(self, locations: list[Location]) -> None:
        self.store.save([l.to_dict() for l in sorted(locations, key=lambda l: l.code)])
