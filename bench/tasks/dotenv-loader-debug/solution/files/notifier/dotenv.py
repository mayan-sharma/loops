"""A small, dependency-free `.env` loader.

The supported syntax is described in README.md.
"""

import re
from pathlib import Path

KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")
EXPORT_RE = re.compile(r"export[ \t]+")
COMMENT_RE = re.compile(r"[ \t]#")
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
BLANKS = " \t"


class DotenvError(ValueError):
    """A line of a .env file could not be parsed."""

    def __init__(self, lineno, reason):
        super().__init__(f"line {lineno}: {reason}")
        self.lineno = lineno
        self.reason = reason


def _double_quoted(text, lineno):
    """text starts after the opening quote; returns (value, rest after closing quote)."""
    out = []
    i = 0
    while i < len(text):
        char = text[i]
        if char == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            out.append(ESCAPES.get(nxt, "\\" + nxt))
            i += 2
        elif char == '"':
            return "".join(out), text[i + 1:]
        else:
            out.append(char)
            i += 1
    raise DotenvError(lineno, "unterminated double-quoted value")


def _value(rest, lineno):
    stripped = rest.lstrip(BLANKS)
    if stripped.startswith("'"):
        end = stripped.find("'", 1)
        if end == -1:
            raise DotenvError(lineno, "unterminated single-quoted value")
        value, tail = stripped[1:end], stripped[end + 1:]
    elif stripped.startswith('"'):
        value, tail = _double_quoted(stripped[1:], lineno)
    else:
        match = COMMENT_RE.search(rest)
        if match:
            rest = rest[:match.start()]
        return rest.strip(BLANKS)
    tail = tail.lstrip(BLANKS)
    if tail and not tail.startswith("#"):
        raise DotenvError(lineno, "unexpected text after closing quote")
    return value


def parse_dotenv(text):
    """Parse the text of a .env file into a dict of str -> str."""
    env = {}
    for lineno, raw in enumerate(text.split("\n"), start=1):
        line = raw.removesuffix("\r").strip(BLANKS)
        if not line or line.startswith("#"):
            continue
        match = EXPORT_RE.match(line)
        if match:
            line = line[match.end():]
        key, sep, rest = line.partition("=")
        if not sep:
            raise DotenvError(lineno, "expected KEY=value")
        key = key.strip(BLANKS)
        if not KEY_RE.match(key):
            raise DotenvError(lineno, f"invalid key {key!r}")
        env[key] = _value(rest, lineno)
    return env


def load_dotenv(path):
    """Read and parse the .env file at `path`."""
    return parse_dotenv(Path(path).read_text(encoding="utf-8"))
