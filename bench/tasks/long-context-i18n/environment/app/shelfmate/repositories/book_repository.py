from __future__ import annotations

from shelfmate.models import Book
from shelfmate.repositories.json_store import JsonStore


class BookRepository:
    """The catalogue, keyed by normalized ISBN."""

    def __init__(self, store: JsonStore):
        self.store = store

    def all(self) -> list[Book]:
        return [Book.from_dict(record) for record in self.store.load()]

    def get(self, isbn: str) -> Book | None:
        return next((book for book in self.all() if book.isbn == isbn), None)

    def add(self, book: Book) -> Book:
        books = self.all()
        books.append(book)
        self.store.save([b.to_dict() for b in books])
        return book

    def count(self) -> int:
        return len(self.store.load())
