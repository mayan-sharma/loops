"""A tiny JSON file store with atomic writes."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from spendwise.utils.errors import StorageError


class JsonStore:
    """Reads and writes one JSON document.

    ``default`` is returned (as a fresh copy) when the file does not exist, so a new
    data directory works without any setup. Writes go to a temporary file in the same
    directory followed by an atomic rename, so a crash never leaves half a file.
    """

    def __init__(self, path: Path, default=None) -> None:
        self.path = Path(path)
        self._default = default

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self):
        if not self.path.exists():
            return json.loads(json.dumps(self._default))
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageError(self.path, f"cannot read file ({exc.strerror})") from None
        if not text.strip():
            return json.loads(json.dumps(self._default))
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise StorageError(self.path, f"invalid JSON at line {exc.lineno}") from None

    def save(self, data) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
