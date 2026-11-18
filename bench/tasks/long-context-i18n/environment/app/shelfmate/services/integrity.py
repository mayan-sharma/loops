"""Consistency checks over the three data files (``check`` command).

The files are edited by hand now and then; these checks find the mistakes that make the
other commands fail or lie.
"""

from __future__ import annotations

from shelfmate.repositories import BookRepository, LoanRepository, MemberRepository
from shelfmate.utils.isbn import is_valid_isbn


def find_problems(books: BookRepository, members: MemberRepository,
                  loans: LoanRepository) -> list[str]:
    problems: list[str] = []
    all_books = books.all()
    book_ids = [book.isbn for book in all_books]
    member_ids = {member.id for member in members.all()}

    for isbn in sorted({i for i in book_ids if book_ids.count(i) > 1}):
        problems.append(f"books.json: ISBN {isbn} appears more than once")
    for book in all_books:
        if not is_valid_isbn(book.isbn):
            problems.append(f"books.json: invalid ISBN {book.isbn}")
        if book.copies < 1:
            problems.append(f"books.json: {book.isbn} has {book.copies} copies")

    active_per_book: dict[str, int] = {}
    for loan in loans.all():
        where = f"loans.json: loan {loan.id}"
        if loan.isbn not in book_ids:
            problems.append(f"{where} refers to unknown ISBN {loan.isbn}")
        if loan.member_id not in member_ids:
            problems.append(f"{where} refers to unknown member {loan.member_id}")
        if loan.due < loan.lent_on:
            problems.append(f"{where} is due before it was lent")
        if loan.returned_on is not None and loan.returned_on < loan.lent_on:
            problems.append(f"{where} was returned before it was lent")
        if loan.is_active:
            active_per_book[loan.isbn] = active_per_book.get(loan.isbn, 0) + 1

    for book in all_books:
        if active_per_book.get(book.isbn, 0) > book.copies:
            problems.append(f"{book.isbn}: {active_per_book[book.isbn]} copies on loan, "
                            f"only {book.copies} owned")
    return problems
