"""`spendwise list`: show individual expenses."""

from __future__ import annotations

from spendwise.cli.commands.common import add_filter_arguments, filter_from_args, positive_int
from spendwise.formatters.listing import render_listing
from spendwise.services.expense_service import SORT_KEYS

HELP = "list expenses"


def register(subparsers) -> None:
    parser = subparsers.add_parser("list", help=HELP, description=HELP)
    add_filter_arguments(parser)
    parser.add_argument("--sort", choices=sorted(SORT_KEYS), default="date")
    parser.add_argument("--limit", type=positive_int, metavar="N", help="show at most N expenses")
    parser.add_argument("--notes", action="store_true", help="show notes next to the merchant")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    flt = filter_from_args(args)
    expenses = ctx.expense_service.list_expenses(flt, sort=args.sort, limit=args.limit)
    if not expenses:
        print(f"No expenses found ({flt.describe()}).")
        return 0
    print(render_listing(expenses, ctx.category_names(), show_notes=args.notes), end="")
    return 0
