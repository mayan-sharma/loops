"""Moving stock from one location to another."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from stockroom.errors import StockError, ValidationError
from stockroom.models import StockLevel
from stockroom.validators import normalize_code, parse_quantity

if TYPE_CHECKING:
    from stockroom.context import AppContext


@dataclass(frozen=True)
class MoveResult:
    sku: str
    quantity: int
    source: StockLevel        # after the move
    destination: StockLevel   # after the move


class TransferService:
    def __init__(self, ctx: "AppContext") -> None:
        self.ctx = ctx

    def move(self, sku: str, source: str, destination: str, quantity) -> MoveResult:
        """Move ``quantity`` units of ``sku`` from ``source`` to ``destination``.

        Both stock levels are written together, so a failed move changes nothing.
        """
        sku = normalize_code(sku, "SKU")
        source = normalize_code(source, "location code")
        destination = normalize_code(destination, "location code")
        if source == destination:
            raise ValidationError("source and destination are the same location")
        item = self.ctx.items.require(sku)
        src = self.ctx.locations.require(source)
        dst = self.ctx.locations.require(destination)
        quantity = parse_quantity(quantity)

        stock = self.ctx.stock
        at_source = stock.quantity(item.sku, src.code)
        if quantity > at_source:
            raise StockError(
                f"insufficient stock of {item.sku} at {src.code}: "
                f"{at_source} on hand, {quantity} requested"
            )
        room = dst.room_for(stock.total_at_location(dst.code))
        if room is not None and quantity > room:
            raise StockError(f"location {dst.code} has room for {room} more units")

        at_destination = stock.quantity(item.sku, dst.code)
        new_source, new_destination = stock.set_many([
            (item.sku, src.code, at_source - quantity),
            (item.sku, dst.code, at_destination + quantity),
        ])
        now = self.ctx.timestamp()
        self.ctx.record("stock.move_out", "stock", new_source.key,
                        StockLevel(item.sku, src.code, at_source).to_dict(),
                        new_source.to_dict(), now)
        self.ctx.record("stock.move_in", "stock", new_destination.key,
                        StockLevel(item.sku, dst.code, at_destination).to_dict(),
                        new_destination.to_dict(), now)
        return MoveResult(item.sku, quantity, new_source, new_destination)
