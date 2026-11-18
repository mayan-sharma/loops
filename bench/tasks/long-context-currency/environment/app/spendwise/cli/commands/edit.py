"""`spendwise edit` and `spendwise delete`: change or remove one expense."""

from __future__ import annotations

from spendwise.formatters.money import format_money

EDIT_HELP = "change fields of an existing expense"
DELETE_HELP = "delete an expense"


def register(subparsers) -> None:
    edit = subparsers.add_parser("edit", help=EDIT_HELP, description=EDIT_HELP)
    edit.add_argument("id", type=int, help="expense id (see `list`)")
    edit.add_argument("--amount", help="new amount in USD")
    edit.add_argument("--merchant", help="new merchant")
    edit.add_argument("--category", "-c", help="new category id")
    edit.add_argument("--date", "-d", help="new date, YYYY-MM-DD")
    edit.add_argument("--note", "-n", help="new note (empty string clears it)")
    edit.add_argument("--tag", "-t", action="append", help="replace the tags (repeatable)")
    edit.set_defaults(handler=run_edit)

    delete = subparsers.add_parser("delete", help=DELETE_HELP, description=DELETE_HELP)
    delete.add_argument("id", type=int, help="expense id (see `list`)")
    delete.set_defaults(handler=run_delete)


def run_edit(args, ctx) -> int:
    changes = {
        "amount": args.amount,
        "merchant": args.merchant,
        "category": args.category,
        "date": args.date,
        "note": args.note,
        "tags": args.tag,
    }
    expense = ctx.expense_service.update_expense(args.id, **changes)
    print(
        f"Updated expense #{expense.id}: {format_money(expense.amount_cents)} at "
        f"{expense.merchant} on {expense.date.isoformat()} ({expense.category})"
    )
    return 0


def run_delete(args, ctx) -> int:
    expense = ctx.expense_service.delete_expense(args.id)
    print(f"Deleted expense #{expense.id} ({format_money(expense.amount_cents)} at {expense.merchant})")
    return 0
