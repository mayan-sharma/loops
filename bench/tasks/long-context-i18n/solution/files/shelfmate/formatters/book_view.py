"""The ``books`` listing."""

from __future__ import annotations

from typing import Sequence

from shelfmate.formatters.table import render_table
from shelfmate.i18n import ENGLISH, Translator
from shelfmate.services import BookEntry
from shelfmate.utils.text import truncate

TITLE_WIDTH = 30
AUTHOR_WIDTH = 20


def book_row(entry: BookEntry) -> list[str]:
    book = entry.book
    return [
        book.isbn,
        truncate(book.title, TITLE_WIDTH),
        truncate(book.author, AUTHOR_WIDTH),
        f"{entry.available}/{book.copies}",
    ]


def render_books(entries: Sequence[BookEntry], t: Translator = ENGLISH) -> str:
    if not entries:
        return t("books.empty")
    headers = ["ISBN", t("column.title"), t("column.author"), t("column.available")]
    rows = [book_row(entry) for entry in entries]
    return "\n".join(render_table(headers, rows, align="lllr"))
