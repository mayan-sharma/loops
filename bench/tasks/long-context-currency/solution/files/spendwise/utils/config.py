"""Where spendwise keeps its data, and other small settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENV_DATA_DIR = "SPENDWISE_DATA_DIR"
DEFAULT_DATA_DIR_NAME = "data"

EXPENSES_FILE = "expenses.json"
CATEGORIES_FILE = "categories.json"
RATES_FILE = "rates.json"

# Amounts are stored as integer cents of this currency.
BASE_CURRENCY = "USD"


@dataclass(frozen=True)
class Settings:
    data_dir: Path

    @property
    def expenses_path(self) -> Path:
        return self.data_dir / EXPENSES_FILE

    @property
    def categories_path(self) -> Path:
        return self.data_dir / CATEGORIES_FILE


def resolve_data_dir(cli_value: str | None = None, environ=None) -> Path:
    """The data directory: ``--data-dir``, then $SPENDWISE_DATA_DIR, then ./data."""
    environ = os.environ if environ is None else environ
    if cli_value:
        return Path(cli_value).expanduser()
    if environ.get(ENV_DATA_DIR):
        return Path(environ[ENV_DATA_DIR]).expanduser()
    return Path.cwd() / DEFAULT_DATA_DIR_NAME


def load_settings(cli_value: str | None = None, environ=None) -> Settings:
    return Settings(data_dir=resolve_data_dir(cli_value, environ))
