"""`spendwise add`: record one expense."""

from __future__ import annotations

import datetime as dt

from spendwise.formatters.money import format_money

HELP = "record an expense"


def register(subparsers) -> None:
    parser = subparsers.add_parser("add", help=HELP, description=HELP)
    parser.add_argument("amount", help="amount in USD, e.g. 12.50 (negative for a refund)")
    parser.add_argument("merchant", help="who was paid")
    parser.add_argument("--category", "-c", required=True, help="category id, e.g. groceries")
    parser.add_argument("--date", "-d", default=None, help="YYYY-MM-DD (default: today)")
    parser.add_argument("--note", "-n", default="", help="free-text note")
    parser.add_argument("--tag", "-t", action="append", default=[], help="tag (repeatable, or comma-separated)")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    date = args.date or dt.date.today().isoformat()
    expense = ctx.expense_service.add_expense(
        date=date,
        amount=args.amount,
        category=args.category,
        merchant=args.merchant,
        note=args.note,
        tags=args.tag,
    )
    kind = "refund" if expense.is_refund else "expense"
    print(
        f"Added {kind} #{expense.id}: {format_money(expense.amount_cents)} at "
        f"{expense.merchant} on {expense.date.isoformat()} ({expense.category})"
    )
    return 0
