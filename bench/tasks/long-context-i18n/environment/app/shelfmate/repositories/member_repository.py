from __future__ import annotations

from shelfmate.models import Member
from shelfmate.repositories.json_store import JsonStore


class MemberRepository:
    """Members, numbered from 1 in the order they registered."""

    def __init__(self, store: JsonStore):
        self.store = store

    def all(self) -> list[Member]:
        members = [Member.from_dict(record) for record in self.store.load()]
        return sorted(members, key=lambda m: m.id)

    def get(self, member_id: int) -> Member | None:
        return next((m for m in self.all() if m.id == member_id), None)

    def next_id(self) -> int:
        return max((m.id for m in self.all()), default=0) + 1

    def add(self, name: str, email: str | None) -> Member:
        members = self.all()
        member = Member(id=self.next_id(), name=name, email=email)
        members.append(member)
        self.store.save([m.to_dict() for m in members])
        return member
