"""Read values out of a loaded config with dotted keys."""

from __future__ import annotations

from typing import Any, Mapping

_MISSING = object()


def get(config: Mapping, dotted: str, default: Any = _MISSING) -> Any:
    """``get(cfg, "database.pool.size")``; raises KeyError unless ``default`` is given."""
    node: Any = config
    for part in dotted.split("."):
        if not isinstance(node, Mapping) or part not in node:
            if default is _MISSING:
                raise KeyError(dotted)
            return default
        node = node[part]
    return node
