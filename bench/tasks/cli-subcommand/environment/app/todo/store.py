"""Load and save todo items as a JSON list."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .models import Item


class StoreError(Exception):
    """The store file exists but cannot be used."""


class Store:
    def __init__(self, path) -> None:
        self.path = Path(path)

    def load(self) -> list[Item]:
        """Return the stored items; a missing file means an empty list."""
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StoreError(f"cannot read {self.path}: {exc}") from exc
        if not isinstance(data, list):
            raise StoreError(f"{self.path}: expected a JSON list")
        return [Item.from_dict(entry) for entry in data]

    def save(self, items: list[Item]) -> None:
        """Write ``items`` atomically (temp file, then rename)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        payload = json.dumps([item.to_dict() for item in items], indent=2)
        tmp.write_text(payload + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def next_id(items: list[Item]) -> int:
        return max((item.id for item in items), default=0) + 1
