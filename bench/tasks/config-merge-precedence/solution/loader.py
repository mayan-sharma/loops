"""Load configuration from defaults, a JSON file and environment variables."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Mapping

from .defaults import DEFAULTS

PREFIX = "APP_"
_MISSING = object()
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigError(Exception):
    """Raised for unreadable config files and unconvertible environment values."""


def read_file(path) -> dict:
    """Read a JSON config file; the top level must be an object."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config file {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be an object")
    return data


def merge(base: Mapping, override: Mapping) -> dict:
    """Return a new dict with ``override`` layered on top of ``base``."""
    result = copy.deepcopy(dict(base))
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(result.get(key), Mapping):
            result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _lookup(tree: Mapping, path: list[str]) -> Any:
    node: Any = tree
    for part in path:
        if not isinstance(node, Mapping) or part not in node:
            return _MISSING
        node = node[part]
    return node


def _coerce(name: str, raw: str, default: Any) -> Any:
    """Convert the string ``raw`` to the type of ``default``."""
    if default is _MISSING or default is None or isinstance(default, str):
        return raw
    if isinstance(default, bool):
        word = raw.strip().lower()
        if word in _TRUE:
            return True
        if word in _FALSE:
            return False
        raise ConfigError(f"{name}: cannot convert {raw!r} to bool")
    try:
        return type(default)(raw)
    except (TypeError, ValueError) as exc:
        kind = type(default).__name__
        raise ConfigError(f"{name}: cannot convert {raw!r} to {kind}") from exc


def env_overrides(env: Mapping[str, str], defaults: Mapping, prefix: str = PREFIX) -> dict:
    """Build a nested dict of overrides from ``prefix``-ed environment variables."""
    overrides: dict = {}
    for name in sorted(env):
        if not name.startswith(prefix) or len(name) == len(prefix):
            continue
        path = [part for part in name[len(prefix):].lower().split("__") if part]
        if not path:
            continue
        value = _coerce(name, env[name], _lookup(defaults, path))
        node = overrides
        for part in path[:-1]:
            node = node.setdefault(part, {})
        node[path[-1]] = value
    return overrides


def load_config(path=None, env: Mapping[str, str] | None = None) -> dict:
    """Return the effective configuration.

    ``path`` is an optional JSON file; ``env`` defaults to ``os.environ``.
    """
    if env is None:
        env = os.environ
    config = merge(DEFAULTS, {})
    if path is not None:
        config = merge(config, read_file(path))
    return merge(config, env_overrides(env, DEFAULTS))
