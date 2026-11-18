"""Opaque pagination cursors handed out to API clients."""

import base64
import binascii
import re

from .models import Event

_ALPHABET = re.compile(r"[A-Za-z0-9_-]+")
_POSITION = re.compile(r"([0-9]+)\|([0-9]+)")


class InvalidCursor(ValueError):
    """A cursor that this module did not produce."""


def encode_cursor(event: Event) -> str:
    """The cursor for the position (created_at, id) of `event` in the listing."""
    raw = f"{event.created_at}|{event.id}".encode("ascii")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def decode_cursor(token: str) -> tuple[int, int]:
    """The (created_at, id) position a cursor points at."""
    if not isinstance(token, str) or not _ALPHABET.fullmatch(token) or len(token) % 4 == 1:
        raise InvalidCursor(f"invalid cursor: {token!r}")
    try:
        text = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode("ascii")
    except (binascii.Error, UnicodeDecodeError):
        raise InvalidCursor(f"invalid cursor: {token!r}") from None
    match = _POSITION.fullmatch(text)
    if not match:
        raise InvalidCursor(f"invalid cursor: {token!r}")
    return int(match.group(1)), int(match.group(2))
