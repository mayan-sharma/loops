"""`spendwise categories`: list (or add) categories."""

from __future__ import annotations

from spendwise.formatters.money import format_money
from spendwise.models.category import Category
from spendwise.utils.amounts import parse_amount

HELP = "list categories, or add one with --add"


def register(subparsers) -> None:
    parser = subparsers.add_parser("categories", help=HELP, description=HELP)
    parser.add_argument("--add", metavar="ID", help="create a category with this id")
    parser.add_argument("--name", help="display name for --add (default: the id, capitalised)")
    parser.add_argument("--budget", metavar="AMOUNT", help="monthly budget for --add, in USD")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    if args.add:
        budget = parse_amount(args.budget) if args.budget else None
        category = Category(args.add.strip().lower(), args.name or args.add.strip().title(), budget)
        ctx.category_repo.add(category)
        print(f"Added category {category.id} ({category.name})")
        return 0
    for category in ctx.category_repo.all():
        budget = f"  budget {format_money(category.monthly_budget_cents)}/month" if category.has_budget else ""
        print(f"{category.id:<16} {category.name}{budget}")
    return 0
