"""Reading JSON config files strictly: no duplicate keys, no NaN/Infinity."""

from __future__ import annotations

import json
from pathlib import Path

from .errors import ConfigError
from .schema import validate


def _no_duplicates(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ConfigError(f"duplicate key {key!r}")
        obj[key] = value
    return obj


def _no_constants(name):
    raise ConfigError(f"{name} is not allowed in config files")


def loads(text: str, source: str = "<string>", schema: dict | None = None):
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{source}: invalid JSON at line {exc.lineno}: {exc.msg}") from None
    except ConfigError as exc:
        raise ConfigError(f"{source}: {exc}") from None
    if schema is not None:
        errors = validate(data, schema)
        if errors:
            lines = "".join(f"\n  {e.path or '(root)'}: {e.message}" for e in errors)
            raise ConfigError(f"{source}: config does not match schema:{lines}", errors)
    return data


def load(path: str | Path, schema: dict | None = None):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"{path}: cannot read: {exc.strerror}") from None
    return loads(text, source=str(path), schema=schema)
