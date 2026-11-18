"""`spendwise stats`: a few quick numbers about your spending."""

from __future__ import annotations

from spendwise.cli.commands.common import add_filter_arguments, filter_from_args
from spendwise.formatters.stats_view import render_stats
from spendwise.services.stats_service import StatsService

HELP = "quick statistics: totals, averages, largest expense, busiest merchant"


def register(subparsers) -> None:
    parser = subparsers.add_parser("stats", help=HELP, description=HELP)
    add_filter_arguments(parser)
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    flt = filter_from_args(args)
    stats = StatsService(ctx.expense_repo, ctx.category_repo).compute(flt)
    if stats is None:
        print(f"No expenses found ({flt.describe()}).")
        return 0
    print(render_stats(stats, ctx.category_names()), end="")
    return 0
