"""``location add|update|delete|list``"""

from __future__ import annotations

from stockroom.cli.commands.common import add_action, group
from stockroom.formatters.stock_view import location_table


def register(sub) -> None:
    actions = group(sub, "location", "storage locations")

    p = add_action(actions, "add", cmd_add, "add a location")
    p.add_argument("code")
    p.add_argument("name")
    p.add_argument("--kind", help="shelf, bin, pallet or dock (default from stockroom.json)")
    p.add_argument("--capacity", help="most units the location holds (default: no limit)")

    p = add_action(actions, "update", cmd_update, "rename a location or change its capacity")
    p.add_argument("code")
    p.add_argument("--name")
    p.add_argument("--capacity")
    p.add_argument("--no-capacity", action="store_true", help="remove the capacity limit")

    p = add_action(actions, "delete", cmd_delete, "remove an empty location")
    p.add_argument("code")

    add_action(actions, "list", cmd_list, "list locations and how full they are")


def cmd_add(ctx, args) -> list[str]:
    location = ctx.location_service.create(args.code, args.name, kind=args.kind,
                                           capacity=args.capacity)
    return [f"added location {location.code}"]


def cmd_update(ctx, args) -> list[str]:
    location, changed = ctx.location_service.update(
        args.code, name=args.name, capacity=args.capacity, clear_capacity=args.no_capacity
    )
    if not changed:
        return [f"no changes to location {location.code}"]
    return [f"updated location {location.code}"]


def cmd_delete(ctx, args) -> list[str]:
    location = ctx.location_service.delete(args.code)
    return [f"deleted location {location.code}"]


def cmd_list(ctx, args) -> list[str]:
    locations = ctx.location_service.list()
    used = {l.code: ctx.location_service.occupancy(l.code) for l in locations}
    return location_table(locations, used)
