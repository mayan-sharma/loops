"""One JSON data file: ``{"version": 1, "<key>": [records...]}``."""

from __future__ import annotations

import json
import os
from pathlib import Path

from stockroom.errors import StorageError

FORMAT_VERSION = 1


class JsonStore:
    def __init__(self, path: Path, key: str) -> None:
        self.path = Path(path)
        self.key = key

    def load(self) -> list[dict]:
        """The records in the file; a missing file has none."""
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(f"cannot read {self.path}: {exc}") from None
        if not isinstance(raw, dict) or not isinstance(raw.get(self.key), list):
            raise StorageError(f"{self.path}: expected an object with a {self.key!r} list")
        version = raw.get("version", FORMAT_VERSION)
        if version != FORMAT_VERSION:
            raise StorageError(f"{self.path}: unsupported format version {version}")
        return raw[self.key]

    def save(self, records: list[dict]) -> None:
        """Replace the file's records (written to a temp file first, then renamed)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": FORMAT_VERSION, self.key: records}
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)
