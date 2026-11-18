"""``item add|update|delete|list|show``"""

from __future__ import annotations

from stockroom.cli.commands.common import add_action, group
from stockroom.formatters.item_view import item_details, item_table


def register(sub) -> None:
    actions = group(sub, "item", "catalogue items")

    p = add_action(actions, "add", cmd_add, "add an item to the catalogue")
    p.add_argument("sku")
    p.add_argument("name")
    p.add_argument("--cost", required=True, help="unit cost, e.g. 0.12")
    p.add_argument("--category")
    p.add_argument("--unit", help="ea (default), box, pack, kg, m or l")
    p.add_argument("--reorder-level", default="0")

    p = add_action(actions, "update", cmd_update, "change an item's fields")
    p.add_argument("sku")
    p.add_argument("--name")
    p.add_argument("--cost")
    p.add_argument("--category", help="new category ('' clears it)")
    p.add_argument("--unit")
    p.add_argument("--reorder-level")

    p = add_action(actions, "delete", cmd_delete, "remove an item that has no stock")
    p.add_argument("sku")

    p = add_action(actions, "list", cmd_list, "list items")
    p.add_argument("--category")

    p = add_action(actions, "show", cmd_show, "show one item and where it is stocked")
    p.add_argument("sku")


def cmd_add(ctx, args) -> list[str]:
    item = ctx.item_service.create(args.sku, args.name, args.cost, category=args.category,
                                   unit=args.unit, reorder_level=args.reorder_level)
    return [f"added item {item.sku}"]


def cmd_update(ctx, args) -> list[str]:
    item, changed = ctx.item_service.update(
        args.sku, name=args.name, unit_cost=args.cost, category=args.category,
        unit=args.unit, reorder_level=args.reorder_level,
    )
    return [f"updated item {item.sku}" if changed else f"no changes to item {item.sku}"]


def cmd_delete(ctx, args) -> list[str]:
    item = ctx.item_service.delete(args.sku)
    return [f"deleted item {item.sku}"]


def cmd_list(ctx, args) -> list[str]:
    return item_table(ctx.item_service.list(args.category), ctx.settings.currency_symbol)


def cmd_show(ctx, args) -> list[str]:
    item = ctx.item_service.get(args.sku)
    levels = ctx.stock_service.levels(sku=item.sku)
    return item_details(item, levels, ctx.settings.currency_symbol)
