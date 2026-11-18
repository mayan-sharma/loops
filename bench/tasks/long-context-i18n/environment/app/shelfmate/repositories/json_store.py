"""A list of records stored under one key of a JSON file.

``books.json`` looks like ``{"books": [...]}``; a missing file is an empty list. Writes go
to a temporary file first and replace the original, so a crash never leaves half a file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from shelfmate.errors import StorageError


class JsonStore:
    def __init__(self, path: Path, key: str):
        self.path = Path(path)
        self.key = key

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(f"cannot read {self.path.name}: {exc}") from exc
        records = data.get(self.key) if isinstance(data, dict) else None
        if not isinstance(records, list):
            raise StorageError(f"{self.path.name} has no '{self.key}' list")
        return records

    def save(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        text = json.dumps({self.key: records}, indent=2, ensure_ascii=False) + "\n"
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            raise StorageError(f"cannot write {self.path.name}: {exc}") from exc
