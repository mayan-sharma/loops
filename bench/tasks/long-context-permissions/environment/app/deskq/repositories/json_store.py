"""A JSON file holding a list of records, written atomically."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from deskq.errors import StorageError


class JsonStore:
    """Reads and writes ``{"version": 1, "<key>": [...]}`` documents."""

    VERSION = 1

    def __init__(self, path: Path, key: str) -> None:
        self.path = Path(path)
        self.key = key

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> list[dict]:
        if not self.path.is_file():
            return []
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise StorageError(f"{self.path.name} is not valid JSON: {exc}") from None
        except OSError as exc:
            raise StorageError(f"cannot read {self.path.name}: {exc}") from None
        if not isinstance(document, dict) or not isinstance(document.get(self.key), list):
            raise StorageError(f"{self.path.name} has no {self.key!r} list")
        if document.get("version", 1) != self.VERSION:
            raise StorageError(f"{self.path.name} has unsupported version {document.get('version')!r}")
        return document[self.key]

    def save(self, records: list[dict]) -> None:
        document = {"version": self.VERSION, self.key: records}
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            os.replace(tmp, self.path)
        except OSError as exc:
            Path(tmp).unlink(missing_ok=True)
            raise StorageError(f"cannot write {self.path.name}: {exc}") from None
