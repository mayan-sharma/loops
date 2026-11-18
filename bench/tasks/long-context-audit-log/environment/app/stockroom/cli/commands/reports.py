"""``report low-stock|valuation|totals``"""

from __future__ import annotations

from stockroom.cli.commands.common import add_action, group
from stockroom.formatters.report_view import low_stock_report, totals_report, valuation_report


def register(sub) -> None:
    actions = group(sub, "report", "read-only reports")
    add_action(actions, "low-stock", cmd_low_stock, "items at or below their reorder level")
    add_action(actions, "valuation", cmd_valuation, "stock value per location")
    add_action(actions, "totals", cmd_totals, "units on hand per item")


def cmd_low_stock(ctx, args) -> list[str]:
    return low_stock_report(ctx.report_service.low_stock())


def cmd_valuation(ctx, args) -> list[str]:
    lines, total = ctx.report_service.valuation()
    return valuation_report(lines, total, ctx.settings.currency_symbol)


def cmd_totals(ctx, args) -> list[str]:
    return totals_report(ctx.report_service.item_totals())
