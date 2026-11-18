"""Durations like "1h30m"."""

import re

_UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "dhms"
_WHOLE = re.compile(r"(?:[0-9]+[dhms]\s*)+", re.ASCII)
_PART = re.compile(r"([0-9]+)([dhms])", re.ASCII)


def parse_duration(text: str) -> int:
    """"1h30m" -> 5400. Units d, h, m, s, each at most once and in that order."""
    if not isinstance(text, str):
        raise TypeError(f"duration must be a string, not {type(text).__name__}")
    stripped = text.strip()
    if not stripped:
        raise ValueError("empty duration")
    if stripped.startswith("-"):
        raise ValueError("negative durations are not supported")
    if not _WHOLE.fullmatch(stripped):
        raise ValueError(f"invalid duration: {text!r}")
    total = 0
    seen: set[str] = set()
    previous = -1
    for number, unit in _PART.findall(stripped):
        if unit in seen:
            raise ValueError(f"duplicate unit {unit!r} in {text!r}")
        rank = _ORDER.index(unit)
        if rank < previous:
            raise ValueError(f"units out of order in {text!r}")
        seen.add(unit)
        previous = rank
        total += int(number) * _UNITS[unit]
    return total


def format_duration(seconds: int) -> str:
    """5400 -> "1h30m", 0 -> "0s"."""
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise TypeError(f"seconds must be an int, not {type(seconds).__name__}")
    if seconds < 0:
        raise ValueError("negative durations are not supported")
    if seconds == 0:
        return "0s"
    parts = []
    for unit in _ORDER:
        count, seconds = divmod(seconds, _UNITS[unit])
        if count:
            parts.append(f"{count}{unit}")
    return "".join(parts)
