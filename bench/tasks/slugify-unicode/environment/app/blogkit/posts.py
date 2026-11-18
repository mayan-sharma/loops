from __future__ import annotations

import datetime as dt
from collections.abc import Collection
from dataclasses import dataclass

from .slug import DEFAULT_MAX_LENGTH, slugify


@dataclass(frozen=True)
class Post:
    title: str
    published: dt.date
    slug: str

    @property
    def permalink(self) -> str:
        return f"/{self.published:%Y/%m}/{self.slug}/"


def unique_slug(title: str, taken: Collection[str],
                max_length: int | None = DEFAULT_MAX_LENGTH) -> str:
    """The slug for ``title``, with ``-2``, ``-3``, ... appended if it is already taken."""
    base = slugify(title, max_length)
    slug = base
    n = 2
    while slug in taken:
        slug = f"{base}-{n}"
        n += 1
    return slug


def new_post(title: str, published: dt.date, taken: Collection[str] = ()) -> Post:
    return Post(title, published, unique_slug(title, taken))
