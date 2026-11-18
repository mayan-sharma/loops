"""Totals for the ``stats`` command."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from shelfmate.repositories import BookRepository, LoanRepository, MemberRepository


@dataclass(frozen=True)
class LibraryStats:
    books: int
    copies: int
    members: int
    active_loans: int
    overdue_loans: int
    fines_cents: int


class ReportService:
    def __init__(self, books: BookRepository, members: MemberRepository,
                 loans: LoanRepository, today: dt.date):
        self.books = books
        self.members = members
        self.loans = loans
        self.today = today

    def stats(self) -> LibraryStats:
        books = self.books.all()
        loans = self.loans.all()
        active = [loan for loan in loans if loan.is_active]
        return LibraryStats(
            books=len(books),
            copies=sum(book.copies for book in books),
            members=len(self.members.all()),
            active_loans=len(active),
            overdue_loans=sum(1 for loan in active if loan.is_overdue(self.today)),
            fines_cents=sum(loan.fine_cents for loan in loans if not loan.is_active),
        )
