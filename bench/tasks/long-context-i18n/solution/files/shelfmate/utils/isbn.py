"""ISBN-10 / ISBN-13 validation. Books are stored under the bare digits."""

from __future__ import annotations

from shelfmate.errors import ValidationError


def strip_isbn(text: str) -> str:
    """Remove hyphens and spaces; ``978-0-306-40615-7`` -> ``9780306406157``."""
    return text.replace("-", "").replace(" ", "").strip().upper()


def _isbn10_ok(digits: str) -> bool:
    if len(digits) != 10 or not digits[:9].isdigit():
        return False
    if not (digits[9].isdigit() or digits[9] == "X"):
        return False
    total = 0
    for position, char in enumerate(digits):
        value = 10 if char == "X" else int(char)
        total += value * (10 - position)
    return total % 11 == 0


def _isbn13_ok(digits: str) -> bool:
    if len(digits) != 13 or not digits.isdigit():
        return False
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    return total % 10 == 0


def is_valid_isbn(text: str) -> bool:
    digits = strip_isbn(text)
    return _isbn10_ok(digits) or _isbn13_ok(digits)


def normalize_isbn(text: str) -> str:
    """The stored form of an ISBN, or :class:`ValidationError` if it is not one."""
    digits = strip_isbn(text)
    if not (_isbn10_ok(digits) or _isbn13_ok(digits)):
        raise ValidationError(msg_id="error.invalid_isbn", isbn=text)
    return digits
