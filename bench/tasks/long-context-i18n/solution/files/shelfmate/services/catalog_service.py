"""The catalogue: adding titles and listing them with their availability."""

from __future__ import annotations

from dataclasses import dataclass

from shelfmate.errors import NotFoundError, ValidationError
from shelfmate.models import Book
from shelfmate.repositories import BookRepository, LoanRepository
from shelfmate.utils.isbn import normalize_isbn, strip_isbn
from shelfmate.utils.text import normalize_space, sort_key


@dataclass(frozen=True)
class BookEntry:
    book: Book
    available: int


class CatalogService:
    def __init__(self, books: BookRepository, loans: LoanRepository):
        self.books = books
        self.loans = loans

    def add_book(self, isbn: str, title: str, author: str, copies: int = 1) -> Book:
        digits = normalize_isbn(isbn)
        title = normalize_space(title)
        author = normalize_space(author)
        if not title:
            raise ValidationError("title must not be empty")
        if not author:
            raise ValidationError("author must not be empty")
        if copies < 1:
            raise ValidationError("copies must be at least 1")
        if self.books.get(digits) is not None:
            raise ValidationError(msg_id="error.duplicate_isbn", isbn=digits)
        return self.books.add(Book(isbn=digits, title=title, author=author, copies=copies))

    def get_book(self, isbn: str) -> Book:
        digits = strip_isbn(isbn)
        book = self.books.get(digits)
        if book is None:
            raise NotFoundError(msg_id="error.book_not_found", isbn=digits)
        return book

    def available_copies(self, book: Book) -> int:
        return book.copies - len(self.loans.active_for_book(book.isbn))

    def list_books(self, available_only: bool = False) -> list[BookEntry]:
        on_loan: dict[str, int] = {}
        for loan in self.loans.active():
            on_loan[loan.isbn] = on_loan.get(loan.isbn, 0) + 1
        entries = [BookEntry(book, book.copies - on_loan.get(book.isbn, 0))
                   for book in self.books.all()]
        if available_only:
            entries = [entry for entry in entries if entry.available > 0]
        return sorted(entries, key=lambda e: (sort_key(e.book.title), e.book.isbn))
