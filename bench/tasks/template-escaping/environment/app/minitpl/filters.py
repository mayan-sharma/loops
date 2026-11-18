"""Built-in filters. Each takes the current value and returns the new one."""

from .markup import Markup


def _join(value):
    return ", ".join(str(item) for item in value)


def _safe(value):
    return Markup("" if value is None else str(value))


FILTERS = {
    "upper": lambda v: str(v).upper(),
    "lower": lambda v: str(v).lower(),
    "title": lambda v: str(v).title(),
    "trim": lambda v: str(v).strip(),
    "length": len,
    "join": _join,
    "first": lambda v: v[0],
    "last": lambda v: v[-1],
    "safe": _safe,
}
