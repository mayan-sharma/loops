"""A small, dependency-free `.env` loader.

The supported syntax is described in README.md.
"""

import re
from pathlib import Path

KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")


class DotenvError(ValueError):
    """A line of a .env file could not be parsed."""

    def __init__(self, lineno, reason):
        super().__init__(f"line {lineno}: {reason}")
        self.lineno = lineno
        self.reason = reason


def _unescape(value):
    return (value.replace("\\n", "\n")
                 .replace("\\t", "\t")
                 .replace('\\"', '"')
                 .replace("\\\\", "\\"))


def parse_dotenv(text):
    """Parse the text of a .env file into a dict of str -> str."""
    env = {}
    for lineno, raw in enumerate(text.split("\n"), start=1):
        line = raw.rstrip("\r")
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise DotenvError(lineno, "expected KEY=value")
        key, value = line.split("=", 1)
        key = key.strip()
        if not KEY_RE.match(key):
            raise DotenvError(lineno, f"invalid key {key!r}")
        # drop trailing comments
        value = value.split("#", 1)[0].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = _unescape(value[1:-1])
        env[key] = value
    return env


def load_dotenv(path):
    """Read and parse the .env file at `path`."""
    return parse_dotenv(Path(path).read_text(encoding="utf-8"))
