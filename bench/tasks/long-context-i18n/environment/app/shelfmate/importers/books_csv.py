"""Reading a catalogue CSV, e.g. the donation spreadsheet volunteers fill in.

Expected header: ``isbn,title,author[,copies]``. Bad rows are reported with their line
number and skipped; good rows are returned in file order.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from shelfmate.errors import ShelfmateError, StorageError
from shelfmate.utils.isbn import normalize_isbn
from shelfmate.utils.text import normalize_space

REQUIRED_COLUMNS = ("isbn", "title", "author")


@dataclass(frozen=True)
class BookRow:
    line: int
    isbn: str
    title: str
    author: str
    copies: int


@dataclass
class ParseResult:
    rows: list[BookRow] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _copies(text: str | None) -> int:
    if text is None or not text.strip():
        return 1
    value = int(text)
    if value < 1:
        raise ValueError("copies must be at least 1")
    return value


def parse_books_csv(text: str) -> ParseResult:
    reader = csv.DictReader(io.StringIO(text))
    columns = [name.strip().lower() for name in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        raise StorageError(f"CSV is missing column(s): {', '.join(missing)}")
    reader.fieldnames = columns
    result = ParseResult()
    seen: set[str] = set()
    for line, record in enumerate(reader, start=2):
        try:
            isbn = normalize_isbn(record.get("isbn") or "")
            title = normalize_space(record.get("title") or "")
            author = normalize_space(record.get("author") or "")
            if not title or not author:
                raise ValueError("title and author are required")
            copies = _copies(record.get("copies"))
        except (ShelfmateError, ValueError) as exc:
            result.problems.append(f"line {line}: {exc}")
            continue
        if isbn in seen:
            result.problems.append(f"line {line}: duplicate ISBN {isbn} in file")
            continue
        seen.add(isbn)
        result.rows.append(BookRow(line, isbn, title, author, copies))
    return result
