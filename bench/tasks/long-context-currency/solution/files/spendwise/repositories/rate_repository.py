"""Exchange rates (``rates.json`` in the data directory).

File layout::

    {"base": "USD", "rates": {"EUR": {"rate": 0.9352, "symbol": "€"}, ...}}

A rate is the amount of that currency worth 1 USD.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from spendwise.repositories.json_store import JsonStore
from spendwise.utils.config import BASE_CURRENCY, RATES_FILE
from spendwise.utils.errors import StorageError, ValidationError


@dataclass(frozen=True)
class Currency:
    code: str
    rate: Decimal
    symbol: str

    def convert(self, usd_cents: int) -> int:
        """USD cents -> cents of this currency, rounded half away from zero."""
        value = Decimal(usd_cents) * self.rate
        return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


USD = Currency(BASE_CURRENCY, Decimal(1), "$")


class RateRepository:
    def __init__(self, data_dir: Path) -> None:
        self.store = JsonStore(Path(data_dir) / RATES_FILE, {"base": BASE_CURRENCY, "rates": {}})

    def get(self, code: str) -> Currency:
        """The currency for ``code``; USD is always available."""
        if code == BASE_CURRENCY:
            return USD
        raw = self.store.load()
        rates = raw.get("rates") if isinstance(raw, dict) else None
        if not isinstance(rates, dict):
            raise StorageError(self.store.path, "expected an object with a 'rates' mapping")
        entry = rates.get(code)
        if not isinstance(entry, dict) or "rate" not in entry:
            raise ValidationError(f"unknown currency '{code}'")
        try:
            rate = Decimal(str(entry["rate"]))
        except ArithmeticError:
            raise StorageError(self.store.path, f"invalid rate for {code}") from None
        return Currency(code, rate, str(entry.get("symbol", code + " ")))
