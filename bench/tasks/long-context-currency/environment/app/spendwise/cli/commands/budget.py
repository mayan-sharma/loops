"""`spendwise budget`: spending against the monthly category budgets."""

from __future__ import annotations

from spendwise.formatters.budget_view import render_budget
from spendwise.utils.dates import current_month, parse_month

HELP = "compare a month's spending with the category budgets"


def register(subparsers) -> None:
    parser = subparsers.add_parser("budget", help=HELP, description=HELP)
    parser.add_argument("--month", metavar="YYYY-MM", help="month to check (default: this month)")
    parser.add_argument("--fail-over", action="store_true",
                        help="exit with status 3 when any category is over budget")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    month = args.month or current_month()
    parse_month(month)  # validate early for a clear error message
    summary = ctx.budget_service.summary(month)
    print(render_budget(summary), end="")
    if args.fail_over and summary.over_budget:
        return 3
    return 0
