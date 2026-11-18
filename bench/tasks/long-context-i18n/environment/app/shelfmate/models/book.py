from __future__ import annotations

from dataclasses import dataclass

from shelfmate.errors import StorageError


@dataclass
class Book:
    """A title in the catalogue; ``copies`` is how many the library owns."""

    isbn: str
    title: str
    author: str
    copies: int = 1

    def to_dict(self) -> dict:
        return {"isbn": self.isbn, "title": self.title, "author": self.author,
                "copies": self.copies}

    @classmethod
    def from_dict(cls, data: dict) -> "Book":
        try:
            return cls(isbn=str(data["isbn"]), title=data["title"], author=data["author"],
                       copies=int(data.get("copies", 1)))
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"malformed book record: {data!r}") from exc
