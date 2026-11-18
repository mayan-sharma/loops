"""Settings: where the data lives and what the invoices say about the seller."""

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR_ENV = "BILLKIT_DATA_DIR"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    currency: str = "EUR"
    seller: str = "Nimbus Cloud Services GmbH"
    #: Invoices whose balance before tax is below this many cents are written off.
    small_balance_cents: int = 50


def resolve_data_dir(cli_value=None, environ=None):
    environ = os.environ if environ is None else environ
    if cli_value:
        return Path(cli_value)
    if environ.get(DATA_DIR_ENV):
        return Path(environ[DATA_DIR_ENV])
    return DEFAULT_DATA_DIR


def load_settings(cli_value=None, environ=None):
    return Settings(data_dir=resolve_data_dir(cli_value, environ))
