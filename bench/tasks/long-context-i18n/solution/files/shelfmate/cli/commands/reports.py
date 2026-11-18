"""``overdue`` and ``stats``."""

from __future__ import annotations

from shelfmate.formatters.loan_view import render_overdue
from shelfmate.formatters.report_view import render_stats


def register(sub) -> None:
    p = sub.add_parser("overdue", help="active loans past their due date")
    p.set_defaults(handler=cmd_overdue)

    p = sub.add_parser("stats", help="catalogue and loan totals")
    p.set_defaults(handler=cmd_stats)


def cmd_overdue(ctx, args) -> str:
    return render_overdue(ctx.loans.overdue(), ctx.today, ctx.t)


def cmd_stats(ctx, args) -> str:
    return render_stats(ctx.reports.stats(), ctx.t)
