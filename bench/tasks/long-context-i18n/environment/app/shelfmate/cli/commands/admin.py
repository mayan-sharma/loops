"""Maintenance commands for the volunteers who look after the data: ``import-books``
and ``check``."""

from __future__ import annotations

from pathlib import Path

from shelfmate.errors import ShelfmateError, StorageError
from shelfmate.importers.books_csv import parse_books_csv
from shelfmate.services.integrity import find_problems


def register(sub) -> None:
    p = sub.add_parser("import-books", help="add titles from a CSV file")
    p.add_argument("path", metavar="CSV")
    p.set_defaults(handler=cmd_import_books)

    p = sub.add_parser("check", help="look for inconsistencies in the data files")
    p.set_defaults(handler=cmd_check)


def cmd_import_books(ctx, args) -> str:
    path = Path(args.path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise StorageError(f"cannot read {path}: {exc}") from exc
    result = parse_books_csv(text)
    lines = list(result.problems)
    added = 0
    for row in result.rows:
        try:
            ctx.catalog.add_book(row.isbn, row.title, row.author, row.copies)
        except ShelfmateError as exc:
            lines.append(f"line {row.line}: {exc}")
            continue
        added += 1
    skipped = len(result.rows) - added + len(result.problems)
    lines.append(f"import-books: {added} added, {skipped} skipped")
    return "\n".join(lines)


def cmd_check(ctx, args) -> str:
    problems = find_problems(ctx.book_repo, ctx.member_repo, ctx.loan_repo)
    if not problems:
        return "check: no problems found"
    return "\n".join([*problems, f"check: {len(problems)} problem(s)"])
