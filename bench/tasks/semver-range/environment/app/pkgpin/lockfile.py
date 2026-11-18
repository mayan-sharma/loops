"""Turn a manifest of dependency specs into exact pins."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

from .resolver import resolve


class ResolutionError(Exception):
    def __init__(self, package: str, spec: str) -> None:
        super().__init__(f"no version of {package!r} matches {spec!r}")
        self.package = package
        self.spec = spec


def pin(manifest: Mapping[str, str], index: Mapping[str, list[str]]) -> dict[str, str]:
    """``{"name": spec}`` + ``{"name": [available versions]}`` -> ``{"name": version}``.

    The result is sorted by package name. Raises ResolutionError for the first package
    (in name order) that has no matching version or is missing from the index.
    """
    pins = {}
    for name in sorted(manifest):
        spec = manifest[name]
        version = resolve(spec, index.get(name, []))
        if version is None:
            raise ResolutionError(name, spec)
        pins[name] = version
    return pins


def write_lockfile(pins: Mapping[str, str], path: str | Path) -> None:
    Path(path).write_text(json.dumps(dict(pins), indent=2, sort_keys=True) + "\n", encoding="utf-8")
