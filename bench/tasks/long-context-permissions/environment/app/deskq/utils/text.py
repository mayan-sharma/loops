"""Small text helpers."""

from __future__ import annotations

import re

TAG_RE = re.compile(r"[^a-z0-9-]+")


def normalize_tag(tag: str) -> str:
    """``"  Billing Issue "`` -> ``"billing-issue"``."""
    cleaned = TAG_RE.sub("-", tag.strip().lower()).strip("-")
    return re.sub(r"-{2,}", "-", cleaned)


def normalize_tags(tags) -> list[str]:
    """Normalise, drop empties and duplicates, keep first-seen order."""
    seen: list[str] = []
    for tag in tags:
        norm = normalize_tag(tag)
        if norm and norm not in seen:
            seen.append(norm)
    return seen


def truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    if width <= 1:
        return text[:width]
    return text[: width - 1] + "…"


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def plural(count: int, noun: str, suffix: str = "s") -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}{suffix}"
