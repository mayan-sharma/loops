from __future__ import annotations

from shelfmate.models import Loan
from shelfmate.repositories.json_store import JsonStore


class LoanRepository:
    """Every loan ever made; returned loans are kept as history."""

    def __init__(self, store: JsonStore):
        self.store = store

    def all(self) -> list[Loan]:
        return sorted((Loan.from_dict(r) for r in self.store.load()), key=lambda l: l.id)

    def active(self) -> list[Loan]:
        return [loan for loan in self.all() if loan.is_active]

    def active_for_member(self, member_id: int) -> list[Loan]:
        return [loan for loan in self.active() if loan.member_id == member_id]

    def active_for_book(self, isbn: str) -> list[Loan]:
        return [loan for loan in self.active() if loan.isbn == isbn]

    def find_active(self, isbn: str, member_id: int) -> Loan | None:
        """The oldest active loan of ``isbn`` to ``member_id``, if any."""
        return next((loan for loan in self.active()
                     if loan.isbn == isbn and loan.member_id == member_id), None)

    def next_id(self) -> int:
        return max((loan.id for loan in self.all()), default=0) + 1

    def add(self, loan: Loan) -> Loan:
        loans = self.all()
        loans.append(loan)
        self._save(loans)
        return loan

    def update(self, loan: Loan) -> Loan:
        loans = [loan if existing.id == loan.id else existing for existing in self.all()]
        self._save(loans)
        return loan

    def _save(self, loans: list[Loan]) -> None:
        self.store.save([loan.to_dict() for loan in loans])
