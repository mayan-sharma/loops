"""JSON Pointer (RFC 6901) helpers, used to say *where* in a config something is."""

from __future__ import annotations

from collections.abc import Iterable


def escape(token: str | int) -> str:
    """One reference token: ``~`` becomes ``~0`` and ``/`` becomes ``~1``."""
    return str(token).replace("~", "~0").replace("/", "~1")


def unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def to_pointer(tokens: Iterable[str | int]) -> str:
    """``["servers", 0, "a/b"]`` -> ``"/servers/0/a~1b"``; no tokens -> ``""`` (the root)."""
    return "".join("/" + escape(t) for t in tokens)


def parse_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"JSON pointer must be empty or start with '/': {pointer!r}")
    return [unescape(t) for t in pointer[1:].split("/")]


def resolve(doc, pointer: str):
    """The value ``pointer`` refers to in ``doc``; ``KeyError`` if there is none."""
    node = doc
    for token in parse_pointer(pointer):
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif (isinstance(node, list) and token.isdigit() and (token == "0" or token[0] != "0")
              and int(token) < len(node)):
            node = node[int(token)]
        else:
            raise KeyError(pointer)
    return node
