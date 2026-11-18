"""Plans, coupons and tax rates: the reference data billing looks things up in."""

from ..errors import DataError, NotFoundError
from ..models import Coupon, Plan
from ..money import to_fraction


class PlanRepository:
    def __init__(self, store):
        self._store = store
        self._plans = None

    def _load(self):
        if self._plans is None:
            self._plans = {raw["code"]: Plan.from_dict(raw) for raw in self._store.load_list("plans.json", "plans")}
        return self._plans

    def get(self, code):
        try:
            return self._load()[code]
        except KeyError:
            raise NotFoundError(f"no plan {code!r}") from None

    def all(self):
        return list(self._load().values())


class CouponRepository:
    def __init__(self, store):
        self._store = store
        self._coupons = None

    def _load(self):
        if self._coupons is None:
            self._coupons = {raw["code"].upper(): Coupon.from_dict(raw)
                             for raw in self._store.load_list("coupons.json", "coupons")}
        return self._coupons

    def find(self, code):
        """The coupon with this code (case-insensitive), or None."""
        return self._load().get((code or "").upper())


class TaxRateRepository:
    """VAT/sales-tax percentages by 2-letter country code (``tax_rates.json``)."""

    def __init__(self, store):
        self._store = store
        self._rates = None

    def _load(self):
        if self._rates is None:
            data = self._store.load("tax_rates.json", default={})
            if not isinstance(data, dict):
                raise DataError("tax_rates.json must contain an object")
            self._rates = {code.upper(): to_fraction(rate) for code, rate in data.get("rates", data).items()}
        return self._rates

    def known(self, country):
        return country.upper() in self._load()

    def rate_for(self, country):
        """The percentage for ``country``; 0 for countries not in the file."""
        return self._load().get(country.upper(), to_fraction(0))
