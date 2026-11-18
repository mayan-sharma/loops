"""Parsers and formatters for single config values."""

import re

_TRUE = {"true", "yes", "on", "1"}
_FALSE = {"false", "no", "off", "0"}

_SIZE = re.compile(r"([0-9]+)([BKMG]?)")
_SIZE_UNITS = {"": 1, "B": 1, "K": 1024, "M": 1024**2, "G": 1024**3}


def parse_bool(text: str) -> bool:
    if not isinstance(text, str):
        raise TypeError(f"expected a string, not {type(text).__name__}")
    word = text.strip().lower()
    if word in _TRUE:
        return True
    if word in _FALSE:
        return False
    raise ValueError(f"invalid boolean: {text!r}")


def parse_size(text: str) -> int:
    """"512" -> 512, "64K" -> 65536, "10M" -> 10485760."""
    if not isinstance(text, str):
        raise TypeError(f"expected a string, not {type(text).__name__}")
    stripped = text.strip()
    if not stripped:
        raise ValueError("empty size")
    if stripped.startswith("-"):
        raise ValueError("negative sizes are not supported")
    match = _SIZE.fullmatch(stripped)
    if not match:
        raise ValueError(f"invalid size: {text!r}")
    number, unit = match.groups()
    return int(number) * _SIZE_UNITS[unit]


def format_size(n: int) -> str:
    """1536 -> "1.5K", 512 -> "512B", 10485760 -> "10M"."""
    if n < 0:
        raise ValueError("negative sizes are not supported")
    for unit in ("G", "M", "K"):
        scale = _SIZE_UNITS[unit]
        if n >= scale:
            value = round(n / scale, 1)
            return f"{value:g}{unit}"
    return f"{n}B"
