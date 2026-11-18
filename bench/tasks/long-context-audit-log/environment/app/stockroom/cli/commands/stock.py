"""``stock receive|issue|count|move|show``"""

from __future__ import annotations

from stockroom.cli.commands.common import add_action, group
from stockroom.formatters.stock_view import stock_table


def register(sub) -> None:
    actions = group(sub, "stock", "stock levels")

    for name, handler, help in (
        ("receive", cmd_receive, "goods arriving at a location"),
        ("issue", cmd_issue, "goods leaving a location"),
        ("count", cmd_count, "record a cycle count (sets the quantity)"),
    ):
        p = add_action(actions, name, handler, help)
        p.add_argument("sku")
        p.add_argument("location")
        p.add_argument("quantity")

    p = add_action(actions, "move", cmd_move, "move stock between locations")
    p.add_argument("sku")
    p.add_argument("source")
    p.add_argument("destination")
    p.add_argument("quantity")

    p = add_action(actions, "show", cmd_show, "list stock levels")
    p.add_argument("--sku")
    p.add_argument("--location")


def cmd_receive(ctx, args) -> list[str]:
    level = ctx.stock_service.receive(args.sku, args.location, args.quantity)
    return [f"received {int(args.quantity)} {level.sku} at {level.location} (now {level.quantity})"]


def cmd_issue(ctx, args) -> list[str]:
    level = ctx.stock_service.issue(args.sku, args.location, args.quantity)
    return [f"issued {int(args.quantity)} {level.sku} from {level.location} (now {level.quantity})"]


def cmd_count(ctx, args) -> list[str]:
    before, after = ctx.stock_service.count(args.sku, args.location, args.quantity)
    if before == after:
        return [f"counted {after.sku} at {after.location}: {after.quantity} (no change)"]
    return [f"counted {after.sku} at {after.location}: {after.quantity} (was {before.quantity})"]


def cmd_move(ctx, args) -> list[str]:
    result = ctx.transfer_service.move(args.sku, args.source, args.destination, args.quantity)
    src, dst = result.source, result.destination
    return [
        f"moved {result.quantity} {result.sku} from {src.location} to {dst.location} "
        f"({src.location} now {src.quantity}, {dst.location} now {dst.quantity})"
    ]


def cmd_show(ctx, args) -> list[str]:
    return stock_table(ctx.stock_service.levels(sku=args.sku, location=args.location))
