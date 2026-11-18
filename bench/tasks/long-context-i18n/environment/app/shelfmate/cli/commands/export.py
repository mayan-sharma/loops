"""``export PATH``: every loan, history included, as CSV for the yearly report."""

from __future__ import annotations

import csv
from pathlib import Path

from shelfmate.errors import StorageError

FIELDS = ["loan_id", "isbn", "title", "member_id", "member", "lent_on", "due",
          "returned_on", "renewals", "fine_cents"]


def register(sub) -> None:
    p = sub.add_parser("export", help="write all loans as CSV")
    p.add_argument("path", metavar="PATH")
    p.set_defaults(handler=cmd_export)


def loan_rows(ctx) -> list[dict]:
    books = {book.isbn: book for book in ctx.book_repo.all()}
    members = {member.id: member for member in ctx.member_repo.all()}
    rows = []
    for loan in ctx.loan_repo.all():
        book = books.get(loan.isbn)
        member = members.get(loan.member_id)
        rows.append({
            "loan_id": loan.id,
            "isbn": loan.isbn,
            "title": book.title if book else "",
            "member_id": loan.member_id,
            "member": member.name if member else "",
            "lent_on": loan.lent_on.isoformat(),
            "due": loan.due.isoformat(),
            "returned_on": loan.returned_on.isoformat() if loan.returned_on else "",
            "renewals": loan.renewals,
            "fine_cents": loan.fine_cents,
        })
    return rows


def cmd_export(ctx, args) -> str:
    rows = loan_rows(ctx)
    path = Path(args.path)
    try:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as exc:
        raise StorageError(f"cannot write {path}: {exc}") from exc
    return f"Exported {len(rows)} loans to {path}"
