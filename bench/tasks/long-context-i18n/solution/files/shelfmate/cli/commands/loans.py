"""``lend``, ``return``, ``renew`` and ``loans``."""

from __future__ import annotations

from shelfmate.cli.commands.common import add_isbn_and_member, positive_int
from shelfmate.formatters.loan_view import render_loans
from shelfmate.formatters.money import format_money
from shelfmate.utils.dates import format_date


def register(sub) -> None:
    p = sub.add_parser("lend", help="lend a copy to a member")
    add_isbn_and_member(p)
    p.add_argument("--days", type=int, help="loan period (default 14)")
    p.set_defaults(handler=cmd_lend)

    p = sub.add_parser("return", help="take a copy back")
    add_isbn_and_member(p)
    p.set_defaults(handler=cmd_return)

    p = sub.add_parser("renew", help="extend a loan")
    add_isbn_and_member(p)
    p.set_defaults(handler=cmd_renew)

    p = sub.add_parser("loans", help="list active loans")
    p.add_argument("--member", type=positive_int, metavar="ID", help="only this member's loans")
    p.set_defaults(handler=cmd_loans)


def cmd_lend(ctx, args) -> str:
    entry = ctx.loans.lend(args.isbn, args.member_id, args.days)
    return ctx.t("loan.lent", title=entry.book.title, member=entry.member.name,
                 due=format_date(entry.loan.due))


def cmd_return(ctx, args) -> str:
    entry = ctx.loans.return_book(args.isbn, args.member_id)
    if entry.loan.fine_cents:
        return ctx.t("loan.returned_late", title=entry.book.title,
                     fine=format_money(entry.loan.fine_cents))
    return ctx.t("loan.returned", title=entry.book.title)


def cmd_renew(ctx, args) -> str:
    entry = ctx.loans.renew(args.isbn, args.member_id)
    return ctx.t("loan.renewed", title=entry.book.title, due=format_date(entry.loan.due))


def cmd_loans(ctx, args) -> str:
    return render_loans(ctx.loans.active_loans(member_id=args.member), ctx.t)
