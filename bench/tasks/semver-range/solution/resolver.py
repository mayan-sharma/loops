"""Pick the version of a package that a dependency spec asks for."""

from __future__ import annotations

import operator
import re
from typing import Callable, Iterable

from .version import Version

_TERM_RE = re.compile(r"^(\^|~|>=|<=|>|<|=)?(\S+)$")

_OPS: dict[str, Callable[[Version, Version], bool]] = {
    "=": operator.eq,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}

Comparator = tuple[str, Version]


class InvalidSpec(ValueError):
    pass


def _upper_caret(v: Version) -> Version:
    if v.major > 0:
        return Version(v.major + 1, 0, 0)
    if v.minor > 0:
        return Version(0, v.minor + 1, 0)
    return Version(0, 0, v.patch + 1)


def parse_spec(spec: str) -> tuple[list[Comparator], list[Version]]:
    """Comparators that must all hold, and the versions written in the spec."""
    comparators: list[Comparator] = []
    written: list[Version] = []
    for raw in spec.split(","):
        term = raw.strip()
        if term == "*":
            continue
        m = _TERM_RE.match(term)
        if not m:
            raise InvalidSpec(f"invalid spec: {spec!r}")
        op, text = m.group(1) or "=", m.group(2)
        try:
            v = Version.parse(text)
        except ValueError:
            raise InvalidSpec(f"invalid spec: {spec!r}") from None
        written.append(v)
        if op == "^":
            comparators += [(">=", v), ("<", _upper_caret(v))]
        elif op == "~":
            comparators += [(">=", v), ("<", Version(v.major, v.minor + 1, 0))]
        else:
            comparators.append((op, v))
    return comparators, written


def _matches(v: Version, comparators: list[Comparator], written: list[Version]) -> bool:
    if not all(_OPS[op](v, bound) for op, bound in comparators):
        return False
    if v.is_prerelease:
        return any(w.is_prerelease and w.release == v.release for w in written)
    return True


def satisfies(version: str, spec: str) -> bool:
    """True if ``version`` matches ``spec``: comma-separated terms such as ``^1.2.3`` or ``>=1.0.0,<2.0.0``."""
    comparators, written = parse_spec(spec)
    return _matches(Version.parse(version), comparators, written)


def resolve(spec: str, versions: Iterable[str]) -> str | None:
    """The highest of ``versions`` that matches ``spec``, or None if none does."""
    comparators, written = parse_spec(spec)
    best: Version | None = None
    best_text: str | None = None
    for text in versions:
        v = Version.parse(text)
        if not _matches(v, comparators, written):
            continue
        if best is None or v > best:
            best, best_text = v, text
    return best_text
