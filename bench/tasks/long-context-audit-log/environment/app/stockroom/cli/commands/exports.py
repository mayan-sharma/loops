"""``export stock [--output FILE]``"""

from __future__ import annotations

from pathlib import Path

from stockroom.cli.commands.common import add_action, group, plural
from stockroom.formatters.csv_export import stock_csv


def register(sub) -> None:
    actions = group(sub, "export", "CSV exports")
    p = add_action(actions, "stock", cmd_stock, "stock levels with their value")
    p.add_argument("--output", help="write to this file instead of stdout")


def cmd_stock(ctx, args) -> list[str]:
    levels = ctx.stock_service.levels()
    items = {item.sku: item for item in ctx.item_service.list()}
    text = stock_csv(levels, items)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        return [f"wrote {plural(len(levels), 'row')} to {args.output}"]
    return text.splitlines()
