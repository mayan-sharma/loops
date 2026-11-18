"""Route patterns such as ``/users/<int:id>/posts/<slug>`` and the router that matches them."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .converters import CONVERTERS, Converter

_PARAM = re.compile(r"<(?:(?P<conv>[a-z]+):)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)>")


@dataclass(frozen=True)
class Match:
    """``path`` matched ``route``; ``params`` holds the converted parameter values."""

    route: "Route"
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def handler(self) -> Callable:
        return self.route.handler


@dataclass(frozen=True)
class Redirect:
    """The client should request ``location`` instead (308 keeps the method and body)."""

    location: str
    status: int = 308


class Route:
    def __init__(self, pattern: str, handler: Callable, name: str | None = None):
        if not pattern.startswith("/"):
            raise ValueError(f"route pattern must start with '/': {pattern!r}")
        self.pattern = pattern
        self.handler = handler
        self.name = name
        self.converters: dict[str, Converter] = {}
        regex = ""
        pos = 0
        for m in _PARAM.finditer(pattern):
            conv_name = m.group("conv") or "str"
            name_ = m.group("name")
            if conv_name not in CONVERTERS:
                raise ValueError(f"unknown converter {conv_name!r} in {pattern!r}")
            if name_ in self.converters:
                raise ValueError(f"duplicate parameter {name_!r} in {pattern!r}")
            conv = CONVERTERS[conv_name]()
            self.converters[name_] = conv
            regex += re.escape(pattern[pos:m.start()]) + f"(?P<{name_}>{conv.regex})"
            pos = m.end()
        regex += re.escape(pattern[pos:])
        self._regex = re.compile("^" + regex + "$")

    @property
    def param_count(self) -> int:
        return len(self.converters)

    def match(self, path: str) -> dict[str, Any] | None:
        m = self._regex.match(path)
        if not m:
            return None
        return {name: self.converters[name].to_python(text)
                for name, text in m.groupdict().items()}

    def build(self, **params) -> str:
        missing = set(self.converters) - set(params)
        extra = set(params) - set(self.converters)
        if missing or extra:
            raise ValueError(f"{self.pattern}: missing {sorted(missing)}, unexpected {sorted(extra)}")

        def segment(m: re.Match) -> str:
            name = m.group("name")
            conv = self.converters[name]
            text = conv.to_url(params[name])
            if not re.fullmatch(conv.regex, text):
                raise ValueError(f"{self.pattern}: bad value for {name!r}: {params[name]!r}")
            return text

        return _PARAM.sub(segment, self.pattern)

    def __repr__(self) -> str:
        return f"Route({self.pattern!r})"


class Router:
    def __init__(self, strict_slashes: bool = True):
        self.strict_slashes = strict_slashes
        self.routes: list[Route] = []
        self._by_name: dict[str, Route] = {}

    def add(self, pattern: str, handler: Callable, name: str | None = None) -> Route:
        route = Route(pattern, handler, name)
        if name is not None:
            if name in self._by_name:
                raise ValueError(f"duplicate route name {name!r}")
            self._by_name[name] = route
        self.routes.append(route)
        return route

    def route(self, pattern: str, name: str | None = None):
        """Decorator form of :meth:`add`; the name defaults to the function name."""
        def decorator(func):
            self.add(pattern, func, name or func.__name__)
            return func
        return decorator

    def _best(self, paths: list[str]) -> Match | None:
        """The highest-precedence route matching any of ``paths``: fewest parameters first
        (static routes have none), then the earliest registered."""
        best = None
        for index, route in enumerate(self.routes):
            for path in paths:
                params = route.match(path)
                if params is not None:
                    key = (route.param_count, index)
                    if best is None or key < best[0]:
                        best = (key, Match(route, params))
                    break
        return best[1] if best else None

    def match(self, path: str) -> Match | Redirect | None:
        if not self.strict_slashes:
            if path != "/" and path.endswith("/"):
                other = path[:-1]
            else:
                other = path + "/"
            return self._best([path, other])
        found = self._best([path])
        if found is not None:
            return found
        if not path.endswith("/") and self._best([path + "/"]) is not None:
            return Redirect(path + "/")
        return None

    def url_for(self, route_name: str, /, **params) -> str:
        try:
            route = self._by_name[route_name]
        except KeyError:
            raise LookupError(f"no route named {route_name!r}") from None
        return route.build(**params)
