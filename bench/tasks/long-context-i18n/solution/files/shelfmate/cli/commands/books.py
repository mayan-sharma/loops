"""``add-book`` and ``books``."""

from __future__ import annotations

from shelfmate.cli.commands.common import positive_int
from shelfmate.formatters.book_view import render_books


def register(sub) -> None:
    p = sub.add_parser("add-book", help="add a title to the catalogue")
    p.add_argument("isbn", metavar="ISBN")
    p.add_argument("title", metavar="TITLE")
    p.add_argument("--author", required=True)
    p.add_argument("--copies", type=positive_int, default=1)
    p.set_defaults(handler=cmd_add_book)

    p = sub.add_parser("books", help="list the catalogue")
    p.add_argument("--available", action="store_true", help="only titles with a copy on the shelf")
    p.set_defaults(handler=cmd_books)


def cmd_add_book(ctx, args) -> str:
    book = ctx.catalog.add_book(args.isbn, args.title, args.author, args.copies)
    return ctx.t("book.added", isbn=book.isbn, title=book.title)


def cmd_books(ctx, args) -> str:
    return render_books(ctx.catalog.list_books(available_only=args.available), ctx.t)
