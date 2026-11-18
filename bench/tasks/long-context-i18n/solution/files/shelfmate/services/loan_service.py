"""Lending, returning and renewing copies."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from shelfmate.errors import LoanError, ValidationError
from shelfmate.models import Book, Loan, Member
from shelfmate.repositories import LoanRepository
from shelfmate.services.catalog_service import CatalogService
from shelfmate.services.fines import late_fee_cents
from shelfmate.services.member_service import MemberService
from shelfmate.utils.config import Settings
from shelfmate.utils.dates import add_days


@dataclass(frozen=True)
class LoanEntry:
    """An active loan together with what the views need to show it."""

    loan: Loan
    book: Book
    member: Member


class LoanService:
    def __init__(self, loans: LoanRepository, catalog: CatalogService,
                 members: MemberService, settings: Settings, today: dt.date):
        self.loans = loans
        self.catalog = catalog
        self.members = members
        self.settings = settings
        self.today = today

    # --- operations -----------------------------------------------------------------

    def lend(self, isbn: str, member_id: int, days: int | None = None) -> LoanEntry:
        """Lend a copy of ``isbn`` to ``member_id`` for ``days`` (default: the loan period)."""
        if days is None:
            days = self.settings.loan_days
        if not 1 <= days <= self.settings.max_loan_days:
            raise ValidationError(
                f"loan period must be between 1 and {self.settings.max_loan_days} days")
        book = self.catalog.get_book(isbn)
        member = self.members.get(member_id)
        limit = self.settings.max_active_loans
        if len(self.loans.active_for_member(member.id)) >= limit:
            raise LoanError(msg_id="error.loan_limit", member=member.name, limit=limit)
        if self.catalog.available_copies(book) <= 0:
            raise LoanError(msg_id="error.no_copies", title=book.title)
        loan = Loan(id=self.loans.next_id(), isbn=book.isbn, member_id=member.id,
                    lent_on=self.today, due=add_days(self.today, days))
        self.loans.add(loan)
        return LoanEntry(loan, book, member)

    def return_book(self, isbn: str, member_id: int) -> LoanEntry:
        """Close the loan and charge the late fee, if any (see ``loan.fine_cents``)."""
        book = self.catalog.get_book(isbn)
        member = self.members.get(member_id)
        loan = self._active_loan(book, member)
        loan.returned_on = self.today
        loan.fine_cents = late_fee_cents(loan.due, self.today, self.settings)
        self.loans.update(loan)
        return LoanEntry(loan, book, member)

    def renew(self, isbn: str, member_id: int) -> LoanEntry:
        """Move the due date one loan period further out."""
        book = self.catalog.get_book(isbn)
        member = self.members.get(member_id)
        loan = self._active_loan(book, member)
        limit = self.settings.max_renewals
        if loan.renewals >= limit:
            raise LoanError(msg_id="error.renew_limit", title=book.title, limit=limit)
        loan.due = add_days(loan.due, self.settings.loan_days)
        loan.renewals += 1
        self.loans.update(loan)
        return LoanEntry(loan, book, member)

    def _active_loan(self, book: Book, member: Member) -> Loan:
        loan = self.loans.find_active(book.isbn, member.id)
        if loan is None:
            raise LoanError(msg_id="error.not_on_loan", title=book.title, member=member.name)
        return loan

    # --- queries ----------------------------------------------------------------------

    def active_loans(self, member_id: int | None = None) -> list[LoanEntry]:
        """Active loans by due date (then loan id), optionally for one member."""
        if member_id is not None:
            self.members.get(member_id)
            loans = self.loans.active_for_member(member_id)
        else:
            loans = self.loans.active()
        entries = [self._entry(loan) for loan in loans]
        return sorted(entries, key=lambda e: (e.loan.due, e.loan.id))

    def overdue(self) -> list[LoanEntry]:
        """Overdue loans, most overdue first (then loan id)."""
        entries = [self._entry(loan) for loan in self.loans.active()
                   if loan.is_overdue(self.today)]
        return sorted(entries, key=lambda e: (-e.loan.days_overdue(self.today), e.loan.id))

    def _entry(self, loan: Loan) -> LoanEntry:
        return LoanEntry(loan, self.catalog.get_book(loan.isbn), self.members.get(loan.member_id))
