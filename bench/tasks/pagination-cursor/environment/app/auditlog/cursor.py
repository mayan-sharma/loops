"""Opaque pagination cursors handed out to API clients."""

import base64

from .models import Event


class InvalidCursor(ValueError):
    """A cursor that this module did not produce."""


def encode_cursor(event: Event) -> str:
    """The cursor for the position of `event` in the listing."""
    return base64.urlsafe_b64encode(str(event.created_at).encode("ascii")).decode("ascii")


def decode_cursor(token: str) -> int:
    """The created_at timestamp a cursor points at."""
    return int(base64.urlsafe_b64decode(token.encode("ascii")).decode("ascii"))
