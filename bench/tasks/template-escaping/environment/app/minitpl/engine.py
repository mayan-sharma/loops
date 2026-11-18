"""Parsing and rendering."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .errors import TemplateError, UndefinedError
from .filters import FILTERS
from .markup import Markup, escape

_TAG = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PART = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+")


@dataclass(frozen=True)
class _Expr:
    path: tuple[str, ...]
    filters: tuple[str, ...]


def _parse_expr(text: str) -> _Expr:
    pieces = [p.strip() for p in text.split("|")]
    path = tuple(pieces[0].split("."))
    if not _NAME.fullmatch(path[0]) or not all(_PART.fullmatch(p) for p in path[1:]):
        raise TemplateError(f"invalid expression: {text.strip()!r}")
    filters = tuple(pieces[1:])
    for name in filters:
        if name not in FILTERS:
            raise TemplateError(f"unknown filter: {name!r}")
    return _Expr(path, filters)


def _to_text(value) -> str:
    return "" if value is None else str(value)


class Template:
    def __init__(self, source: str, autoescape: bool = True) -> None:
        self.source = source
        self.autoescape = autoescape
        self._parts: list[str | _Expr] = []
        pos = 0
        for match in _TAG.finditer(source):
            self._parts.append(source[pos:match.start()])
            self._parts.append(_parse_expr(match.group(1)))
            pos = match.end()
        self._parts.append(source[pos:])

    def render(self, context: Mapping) -> str:
        out = []
        for part in self._parts:
            out.append(part if isinstance(part, str) else self._render_expr(part, context))
        return "".join(out)

    def _lookup(self, path: tuple[str, ...], context: Mapping):
        if path[0] not in context:
            raise UndefinedError(f"{path[0]!r} is undefined")
        value = context[path[0]]
        for i, part in enumerate(path[1:], start=1):
            dotted = ".".join(path[: i + 1])
            if isinstance(value, Mapping) and part in value:
                value = value[part]
            elif part.isdigit() and isinstance(value, (list, tuple)):
                try:
                    value = value[int(part)]
                except IndexError:
                    raise UndefinedError(f"{dotted!r} is undefined") from None
            elif not part.startswith("_") and hasattr(value, part):
                value = getattr(value, part)
            else:
                raise UndefinedError(f"{dotted!r} is undefined")
        return value

    def _render_expr(self, expr: _Expr, context: Mapping) -> str:
        value = self._lookup(expr.path, context)
        for name in expr.filters:
            value = FILTERS[name](value)
        if len(expr.path) > 1:
            # dotted lookups (user.name) go straight into the output
            return _to_text(value)
        if self.autoescape and not isinstance(value, Markup):
            return escape(_to_text(value))
        return _to_text(value)


def render(source: str, context: Mapping, autoescape: bool = True) -> str:
    return Template(source, autoescape=autoescape).render(context)
