from __future__ import annotations

from dataclasses import dataclass

from shelfmate.errors import StorageError


@dataclass
class Member:
    """A registered borrower."""

    id: int
    name: str
    email: str | None = None

    def to_dict(self) -> dict:
        data = {"id": self.id, "name": self.name}
        if self.email:
            data["email"] = self.email
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Member":
        try:
            return cls(id=int(data["id"]), name=data["name"], email=data.get("email") or None)
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"malformed member record: {data!r}") from exc
