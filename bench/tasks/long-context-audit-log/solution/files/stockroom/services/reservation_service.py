"""Reserving stock for customer orders, and releasing reservations."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from stockroom.errors import StockError, ValidationError
from stockroom.models.reservation import Reservation
from stockroom.validators import normalize_code, parse_count, parse_quantity

if TYPE_CHECKING:
    from stockroom.context import AppContext

ORDER_PATTERN = re.compile(r"^[A-Z]{2,4}-\d{1,8}$")


def clean_order(value: str) -> str:
    order = str(value).strip().upper()
    if not ORDER_PATTERN.match(order):
        raise ValidationError(f"invalid order number {value!r} (e.g. SO-1042)")
    return order


class ReservationService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def list(self, sku: str | None = None) -> list[Reservation]:
        if sku is None:
            return self.ctx.reservations.all()
        return self.ctx.reservations.for_sku(normalize_code(sku, "SKU"))

    def available(self, sku: str) -> int:
        """Units on hand (all locations) that are not reserved."""
        return self.ctx.stock.total_for_sku(sku) - self.ctx.reservations.reserved_units(sku)

    def reserve(self, order: str, sku: str, quantity) -> Reservation:
        order = clean_order(order)
        item = self.ctx.items.require(normalize_code(sku, "SKU"))
        quantity = parse_quantity(quantity)
        available = self.available(item.sku)
        if quantity > available:
            raise StockError(f"only {available} units of {item.sku} available")
        reservation = Reservation(
            id=self.ctx.reservations.next_id(),
            order=order,
            sku=item.sku,
            quantity=quantity,
            created_at=self.ctx.timestamp(),
        )
        self.ctx.reservations.add(reservation)
        self.ctx.record("reservation.create", "reservation", str(reservation.id), None,
                        reservation.to_dict(), reservation.created_at)
        return reservation

    def release(self, reservation_id) -> Reservation:
        """Drop a reservation (the order was picked or cancelled)."""
        reservation = self.ctx.reservations.require(parse_count(reservation_id, "reservation id", 1))
        self.ctx.reservations.delete(reservation.id)
        self.ctx.record("reservation.release", "reservation", str(reservation.id),
                        reservation.to_dict(), None)
        return reservation
