"""Argument helpers shared by several commands."""

from __future__ import annotations

import argparse

from spendwise.services.filters import DateRange, ExpenseFilter


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a whole number, got '{text}'") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def add_filter_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("filters")
    group.add_argument("--from", dest="start", metavar="YYYY-MM-DD", help="first day to include")
    group.add_argument("--to", dest="end", metavar="YYYY-MM-DD", help="last day to include")
    group.add_argument("--month", metavar="YYYY-MM", help="shorthand for --from/--to of one month")
    group.add_argument("--category", help="only this category id")
    group.add_argument("--merchant", help="merchant contains this text (case-insensitive)")
    group.add_argument("--tag", help="only expenses with this tag")
    group.add_argument("--no-refunds", action="store_true", help="leave out refunds")


def filter_from_args(args) -> ExpenseFilter:
    """Build an ExpenseFilter from the options added by add_filter_arguments."""
    if getattr(args, "month", None):
        if args.start or args.end:
            from spendwise.utils.errors import ValidationError

            raise ValidationError("use either --month or --from/--to, not both")
        dates = DateRange.for_month(args.month)
    else:
        dates = DateRange.from_strings(args.start, args.end)
    return ExpenseFilter(
        dates=dates,
        category=(args.category or "").strip().lower() or None,
        merchant=args.merchant or None,
        tag=args.tag or None,
        include_refunds=not args.no_refunds,
    )
