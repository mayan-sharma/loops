"""Comments, stored in ``comments.json``."""

from __future__ import annotations

from pathlib import Path

from deskq.models.comment import Comment
from deskq.repositories.json_store import JsonStore


class CommentRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / "comments.json", "comments")

    def all(self) -> list[Comment]:
        comments = [Comment.from_dict(record) for record in self.store.load()]
        return sorted(comments, key=lambda c: c.id)

    def for_ticket(self, ticket_id: int) -> list[Comment]:
        return [c for c in self.all() if c.ticket_id == ticket_id]

    def next_id(self) -> int:
        return max((c.id for c in self.all()), default=0) + 1

    def add(self, comment: Comment) -> Comment:
        comments = self.all()
        comments.append(comment)
        self._save(comments)
        return comment

    def delete_for_ticket(self, ticket_id: int) -> int:
        comments = self.all()
        remaining = [c for c in comments if c.ticket_id != ticket_id]
        if len(remaining) != len(comments):
            self._save(remaining)
        return len(comments) - len(remaining)

    def _save(self, comments: list[Comment]) -> None:
        self.store.save([c.to_dict() for c in comments])
