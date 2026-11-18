"""Field-level parsing and validation shared by the CLI, the services and the importers.

Every function takes the raw value (usually a string from the command line or a CSV
cell) and returns the clean value, or raises :class:`ValidationError`.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from stockroom.errors import ValidationError

CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,19}$")


def normalize_code(value: str, field: str) -> str:
    """SKUs and location codes: upper-cased; letters, digits and '-', at most 20 long."""
    code = str(value).strip().upper()
    if not CODE_PATTERN.match(code):
        raise ValidationError(
            f"invalid {field} {value!r} (letters, digits and '-', at most 20 characters)"
        )
    return code


def require_text(value: str | None, field: str, max_length: int = 80) -> str:
    text = "" if value is None else " ".join(str(value).split())
    if not text:
        raise ValidationError(f"{field} must not be empty")
    if len(text) > max_length:
        raise ValidationError(f"{field} is longer than {max_length} characters")
    return text


def parse_cost(value) -> float:
    """A unit cost: a non-negative number with at most 2 decimal places."""
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValidationError(f"unit cost must be a number, not {value!r}") from None
    if not amount.is_finite():
        raise ValidationError(f"unit cost must be a number, not {value!r}")
    if amount < 0:
        raise ValidationError("unit cost must not be negative")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValidationError("unit cost has more than 2 decimal places")
    return float(amount)


def parse_count(value, field: str, minimum: int = 0) -> int:
    """A whole number of at least ``minimum``."""
    text = str(value).strip()
    try:
        number = int(text)
    except ValueError:
        raise ValidationError(f"{field} must be a whole number, not {value!r}") from None
    if number < minimum:
        raise ValidationError(f"{field} must be at least {minimum}")
    return number


def parse_quantity(value) -> int:
    """A quantity to receive, issue or move: a whole number above zero."""
    try:
        number = int(str(value).strip())
    except ValueError:
        number = 0
    if number <= 0:
        raise ValidationError(f"quantity must be a positive whole number, not {value!r}")
    return number
