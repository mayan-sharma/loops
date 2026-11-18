"""Semantic versions (https://semver.org), without build metadata."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass

_NUM = r"0|[1-9]\d*"
_IDENT = r"[0-9A-Za-z-]+"
VERSION_RE = re.compile(
    rf"^(?P<major>{_NUM})\.(?P<minor>{_NUM})\.(?P<patch>{_NUM})"
    rf"(?:-(?P<pre>{_IDENT}(?:\.{_IDENT})*))?$"
)


class InvalidVersion(ValueError):
    pass


def _pre_key(pre: tuple[str, ...]) -> tuple:
    # Numeric identifiers compare numerically and sort before alphanumeric ones.
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre)


@functools.total_ordering
@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()

    @classmethod
    def parse(cls, text: str) -> "Version":
        m = VERSION_RE.match(text.strip())
        if not m:
            raise InvalidVersion(f"invalid version: {text!r}")
        pre = tuple(m["pre"].split(".")) if m["pre"] else ()
        for ident in pre:
            if ident.isdigit() and len(ident) > 1 and ident.startswith("0"):
                raise InvalidVersion(f"invalid version: {text!r} (leading zero in {ident!r})")
        return cls(int(m["major"]), int(m["minor"]), int(m["patch"]), pre)

    @property
    def release(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    @property
    def is_prerelease(self) -> bool:
        return bool(self.prerelease)

    def _key(self) -> tuple:
        # A pre-release sorts before the release it precedes: 1.0.0-rc.1 < 1.0.0.
        if self.prerelease:
            return (self.release, 0, _pre_key(self.prerelease))
        return (self.release, 1, ())

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._key() < other._key()

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        return text
