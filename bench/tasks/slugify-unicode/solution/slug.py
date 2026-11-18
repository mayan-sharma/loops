"""URL slugs for post titles."""

from __future__ import annotations

import re
import unicodedata

_NON_ALNUM_RUN = re.compile(r"[^a-z0-9]+")

DEFAULT_MAX_LENGTH = 60


def slugify(title: str, max_length: int | None = DEFAULT_MAX_LENGTH) -> str:
    """``"Crème brûlée!"`` -> ``"creme-brulee"``.

    ``max_length=None`` means no limit; a longer slug is cut at the last word boundary
    that fits (or hard-cut when even the first word is too long). An empty slug becomes
    ``"untitled"``.
    """
    if max_length is not None and max_length < 1:
        raise ValueError("max_length must be at least 1")
    text = unicodedata.normalize("NFKD", title)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    slug = _NON_ALNUM_RUN.sub("-", text.lower()).strip("-")
    if max_length is not None and len(slug) > max_length:
        if slug[max_length] == "-":
            slug = slug[:max_length]
        else:
            cut = slug[:max_length]
            boundary = cut.rfind("-")
            slug = cut[:boundary] if boundary > 0 else cut
    return slug or "untitled"
