"""The audit trail, stored in ``audit.json``."""

from __future__ import annotations

from pathlib import Path

from deskq.repositories.json_store import JsonStore


class AuditRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / "audit.json", "entries")

    def all(self) -> list[dict]:
        return self.store.load()

    def append(self, entry: dict) -> None:
        entries = self.all()
        entries.append(entry)
        self.store.save(entries)
