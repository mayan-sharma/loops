"""Registering members and looking them up."""

from __future__ import annotations

from dataclasses import dataclass

from shelfmate.errors import NotFoundError, ValidationError
from shelfmate.models import Member
from shelfmate.repositories import LoanRepository, MemberRepository
from shelfmate.utils.text import normalize_space


@dataclass(frozen=True)
class MemberEntry:
    member: Member
    active_loans: int


class MemberService:
    def __init__(self, members: MemberRepository, loans: LoanRepository):
        self.members = members
        self.loans = loans

    def register(self, name: str, email: str | None = None) -> Member:
        name = normalize_space(name)
        if not name:
            raise ValidationError("member name must not be empty")
        if email is not None:
            email = email.strip()
            if email and "@" not in email:
                raise ValidationError(f"invalid email address '{email}'")
        return self.members.add(name, email or None)

    def get(self, member_id: int) -> Member:
        member = self.members.get(member_id)
        if member is None:
            raise NotFoundError(msg_id="error.member_not_found", id=member_id)
        return member

    def list_members(self) -> list[MemberEntry]:
        counts: dict[int, int] = {}
        for loan in self.loans.active():
            counts[loan.member_id] = counts.get(loan.member_id, 0) + 1
        return [MemberEntry(m, counts.get(m.id, 0)) for m in self.members.all()]
