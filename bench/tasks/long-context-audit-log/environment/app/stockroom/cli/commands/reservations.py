"""``reservation add|release|list``"""

from __future__ import annotations

from stockroom.cli.commands.common import add_action, group
from stockroom.formatters.table import Column, render_table

COLUMNS = [Column("Id", 4, "right"), Column("Order", 12), Column("SKU", 12),
           Column("Quantity", 8, "right"), Column("Created", 20)]


def register(sub) -> None:
    actions = group(sub, "reservation", "stock reserved for customer orders")

    p = add_action(actions, "add", cmd_add, "reserve units of an item for an order")
    p.add_argument("order")
    p.add_argument("sku")
    p.add_argument("quantity")

    p = add_action(actions, "release", cmd_release, "drop a reservation")
    p.add_argument("id")

    p = add_action(actions, "list", cmd_list, "list reservations")
    p.add_argument("--sku")


def cmd_add(ctx, args) -> list[str]:
    r = ctx.reservation_service.reserve(args.order, args.sku, args.quantity)
    return [f"reserved {r.quantity} {r.sku} for order {r.order} (reservation {r.id})"]


def cmd_release(ctx, args) -> list[str]:
    r = ctx.reservation_service.release(args.id)
    return [f"released reservation {r.id}"]


def cmd_list(ctx, args) -> list[str]:
    reservations = ctx.reservation_service.list(args.sku)
    if not reservations:
        return ["no reservations"]
    rows = [[r.id, r.order, r.sku, r.quantity, r.created_at] for r in reservations]
    return render_table(COLUMNS, rows)
