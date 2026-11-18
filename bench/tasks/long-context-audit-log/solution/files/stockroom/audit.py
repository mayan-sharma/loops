"""The audit trail (STK-88): one JSON line per change, appended to ``Settings.audit_log``."""

from __future__ import annotations

import json
from pathlib import Path


class AuditLog:
    def __init__(self, path: Path | None) -> None:
        self.path = None if path is None else Path(path)

    @property
    def enabled(self) -> bool:
        return self.path is not None

    def last_seq(self) -> int:
        if self.path is None or not self.path.exists():
            return 0
        lines = [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not lines:
            return 0
        return int(json.loads(lines[-1])["seq"])

    def append(self, timestamp: str, actor: str, action: str, entity: str, entity_id: str,
               before: dict | None, after: dict | None) -> None:
        if self.path is None:
            return
        entry = {
            "seq": self.last_seq() + 1,
            "ts": timestamp,
            "actor": actor,
            "action": action,
            "entity": entity,
            "id": entity_id,
            "before": before,
            "after": after,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
