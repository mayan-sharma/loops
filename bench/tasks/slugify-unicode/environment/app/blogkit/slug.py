"""URL slugs for post titles."""

from __future__ import annotations

import re

_NON_ALNUM = re.compile(r"[^a-z0-9]")
_DASHES = re.compile(r"-{2,}")

DEFAULT_MAX_LENGTH = 60


def slugify(title: str, max_length: int | None = DEFAULT_MAX_LENGTH) -> str:
    """``"Hello, World!"`` -> ``"hello-world"``.

    ``max_length=None`` means no limit.
    """
    if max_length is not None and max_length < 1:
        raise ValueError("max_length must be at least 1")
    slug = _NON_ALNUM.sub("-", title.lower())
    slug = _DASHES.sub("-", slug)
    if max_length is not None:
        slug = slug[:max_length]
    return slug
