"""Pick the version of a package that a dependency spec asks for."""

from __future__ import annotations

from typing import Iterable

from .version import Version


def satisfies(version: str, spec: str) -> bool:
    """True if ``version`` matches ``spec``.

    Supported specs: ``*`` (any release, no pre-releases) and an exact version.
    """
    v = Version.parse(version)
    spec = spec.strip()
    if spec == "*":
        return not v.is_prerelease
    return v == Version.parse(spec)


def resolve(spec: str, versions: Iterable[str]) -> str | None:
    """The highest of ``versions`` that matches ``spec``, or None if none does."""
    best: Version | None = None
    best_text: str | None = None
    for text in versions:
        if not satisfies(text, spec):
            continue
        v = Version.parse(text)
        if best is None or v > best:
            best, best_text = v, text
    return best_text
