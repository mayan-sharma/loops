"""Users, stored in ``users.json``."""

from __future__ import annotations

from pathlib import Path

from deskq.errors import NotFoundError, ValidationError
from deskq.models.user import User
from deskq.repositories.json_store import JsonStore


class UserRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / "users.json", "users")

    def all(self) -> list[User]:
        users = [User.from_dict(record) for record in self.store.load()]
        return sorted(users, key=lambda u: u.username)

    def find(self, username: str) -> User | None:
        return next((u for u in self.all() if u.username == username), None)

    def get(self, username: str) -> User:
        user = self.find(username)
        if user is None:
            raise NotFoundError(f"unknown user {username!r}")
        return user

    def add(self, user: User) -> User:
        users = self.all()
        if any(u.username == user.username for u in users):
            raise ValidationError(f"user {user.username!r} already exists")
        users.append(user)
        self._save(users)
        return user

    def save(self, user: User) -> User:
        users = self.all()
        for index, existing in enumerate(users):
            if existing.username == user.username:
                users[index] = user
                self._save(users)
                return user
        raise NotFoundError(f"unknown user {user.username!r}")

    def _save(self, users: list[User]) -> None:
        self.store.save([u.to_dict() for u in sorted(users, key=lambda u: u.username)])
