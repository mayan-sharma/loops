"""Settings for one data directory.

A data directory holds ``items.json``, ``locations.json``, ``stock.json`` and
``reservations.json``, plus an optional ``stockroom.json`` with settings::

    {
      "currency_symbol": "$",
      "low_stock_margin": 0,
      "default_location_kind": "shelf",
      "audit_log": "audit.jsonl"
    }

Every key is optional. ``audit_log`` is reserved for the audit trail (STK-88): a path
relative to the data directory (or absolute); ``null`` turns the audit trail off.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from stockroom.errors import StorageError, ValidationError

CONFIG_FILE = "stockroom.json"
DATA_DIR_ENV = "STOCKROOM_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")
DEFAULT_AUDIT_LOG = "audit.jsonl"
LOCATION_KINDS = ("shelf", "bin", "pallet", "dock")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    currency_symbol: str = "$"
    low_stock_margin: int = 0
    default_location_kind: str = "shelf"
    audit_log: str | None = DEFAULT_AUDIT_LOG

    @property
    def items_path(self) -> Path:
        return self.data_dir / "items.json"

    @property
    def locations_path(self) -> Path:
        return self.data_dir / "locations.json"

    @property
    def stock_path(self) -> Path:
        return self.data_dir / "stock.json"

    @property
    def reservations_path(self) -> Path:
        return self.data_dir / "reservations.json"

    @property
    def audit_log_path(self) -> Path | None:
        """Where audit entries go, or None when the audit trail is turned off."""
        if self.audit_log is None:
            return None
        path = Path(self.audit_log)
        return path if path.is_absolute() else self.data_dir / path


def resolve_data_dir(cli_value: str | None, environ: dict[str, str] | None = None) -> Path:
    """``--data-dir`` wins, then ``$STOCKROOM_DATA_DIR``, then ``./data``."""
    environ = os.environ if environ is None else environ
    if cli_value:
        return Path(cli_value)
    if environ.get(DATA_DIR_ENV):
        return Path(environ[DATA_DIR_ENV])
    return DEFAULT_DATA_DIR


def load_settings(data_dir: Path) -> Settings:
    data_dir = Path(data_dir)
    path = data_dir / CONFIG_FILE
    if not path.exists():
        return Settings(data_dir=data_dir)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StorageError(f"cannot read {path}: {exc}") from None
    if not isinstance(raw, dict):
        raise StorageError(f"{path}: expected a JSON object")

    values = {}
    if "currency_symbol" in raw:
        values["currency_symbol"] = _expect(raw, "currency_symbol", str)
    if "low_stock_margin" in raw:
        margin = _expect(raw, "low_stock_margin", int)
        if margin < 0:
            raise ValidationError("low_stock_margin must not be negative")
        values["low_stock_margin"] = margin
    if "default_location_kind" in raw:
        kind = _expect(raw, "default_location_kind", str)
        if kind not in LOCATION_KINDS:
            raise ValidationError(
                f"default_location_kind must be one of {', '.join(LOCATION_KINDS)}"
            )
        values["default_location_kind"] = kind
    if "audit_log" in raw:
        audit = raw["audit_log"]
        if audit is not None and (not isinstance(audit, str) or not audit.strip()):
            raise ValidationError("audit_log must be a path or null")
        values["audit_log"] = audit
    return Settings(data_dir=data_dir, **values)


def _expect(raw: dict, key: str, kind: type):
    value = raw[key]
    if not isinstance(value, kind) or isinstance(value, bool):
        raise ValidationError(f"{CONFIG_FILE}: {key} must be a {kind.__name__}")
    return value
