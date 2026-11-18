"""Reservations in ``reservations.json``, kept in id order."""

from __future__ import annotations

from stockroom.errors import NotFoundError
from stockroom.models.reservation import Reservation
from stockroom.repositories.json_store import JsonStore


class ReservationRepository:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def all(self) -> list[Reservation]:
        return sorted((Reservation.from_dict(r) for r in self.store.load()), key=lambda r: r.id)

    def for_sku(self, sku: str) -> list[Reservation]:
        return [r for r in self.all() if r.sku == sku]

    def reserved_units(self, sku: str) -> int:
        return sum(r.quantity for r in self.for_sku(sku))

    def require(self, reservation_id: int) -> Reservation:
        for reservation in self.all():
            if reservation.id == reservation_id:
                return reservation
        raise NotFoundError(f"no reservation {reservation_id}")

    def next_id(self) -> int:
        return max((r.id for r in self.all()), default=0) + 1

    def add(self, reservation: Reservation) -> None:
        self._write([*self.all(), reservation])

    def delete(self, reservation_id: int) -> None:
        remaining = [r for r in self.all() if r.id != reservation_id]
        self._write(remaining)

    def _write(self, reservations: list[Reservation]) -> None:
        self.store.save([r.to_dict() for r in sorted(reservations, key=lambda r: r.id)])
