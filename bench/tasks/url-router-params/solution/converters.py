"""Path parameter converters: ``<name>`` (str) and ``<int:name>``."""

from __future__ import annotations


class Converter:
    #: regex for one path segment (no anchors, no groups)
    regex = r"[^/]+"

    def to_python(self, text: str):
        return text

    def to_url(self, value) -> str:
        return str(value)


class StrConverter(Converter):
    regex = r"[^/]+"


class IntConverter(Converter):
    regex = r"0|[1-9][0-9]*"

    def to_python(self, text: str) -> int:
        return int(text)

    def to_url(self, value) -> str:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"int parameter needs an int, got {value!r}")
        return str(value)


CONVERTERS: dict[str, type[Converter]] = {
    "str": StrConverter,
    "int": IntConverter,
}
