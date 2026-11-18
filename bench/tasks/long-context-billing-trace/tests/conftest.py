import io
import json

import pytest

from billkit.cli.main import main
from billkit.context import AppContext
from billkit.services import InvoiceService

PLANS = [
    {"code": "starter", "name": "Starter", "price_cents": 1900, "included_calls": 10000, "overage_per_1000_cents": 50},
    {"code": "pro", "name": "Pro", "price_cents": 4900, "included_calls": 50000, "overage_per_1000_cents": 40},
    {"code": "business", "name": "Business", "price_cents": 9900, "included_calls": 200000,
     "overage_per_1000_cents": 30},
]
COUPONS = [
    {"code": "WELCOME20", "kind": "percent", "value": 20, "expires": "2024-06-30"},
    {"code": "FLAT10", "kind": "amount", "value": 1000},
    {"code": "HALF", "kind": "percent", "value": 50},
    {"code": "OLD15", "kind": "percent", "value": 15, "expires": "2023-05-31"},
]
TAX_RATES = {"rates": {"DE": 19, "FR": 20, "NL": 21, "GB": 20, "CH": 8.1, "US": 0}}


class Billing:
    """A throwaway data directory plus helpers to build invoices from it."""

    def __init__(self, root):
        self.root = root
        self.customers, self.subscriptions, self.usage, self.charges = [], [], [], []

    def customer(self, cid, country="DE", tier="none", **extra):
        self.customers.append({"id": cid, "name": extra.pop("name", cid.title()), "country": country,
                               "tier": tier, **extra})
        return self

    def subscription(self, sid, customer, plan, seats=1, start="2023-01-01", **extra):
        self.subscriptions.append({"id": sid, "customer": customer, "plan": plan, "seats": seats,
                                   "start": start, **extra})
        return self

    def calls(self, customer, date, calls):
        self.usage.append({"customer": customer, "date": date, "calls": calls})
        return self

    def charge(self, customer, date, description, amount_cents):
        self.charges.append({"customer": customer, "date": date, "description": description,
                             "amount_cents": amount_cents})
        return self

    def write(self):
        files = {
            "plans.json": {"plans": PLANS},
            "coupons.json": {"coupons": COUPONS},
            "tax_rates.json": TAX_RATES,
            "customers.json": {"customers": self.customers},
            "subscriptions.json": {"subscriptions": self.subscriptions},
            "usage.json": {"usage": self.usage},
            "charges.json": {"charges": self.charges},
        }
        self.root.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (self.root / name).write_text(json.dumps(data, indent=2), encoding="utf-8")
        return self

    def invoice(self, customer_id, month):
        self.write()
        return InvoiceService(AppContext.for_data_dir(self.root)).build(customer_id, month)

    def cli(self, *args):
        self.write()
        out, err = io.StringIO(), io.StringIO()
        code = main(["--data-dir", str(self.root), *args], out=out, err=err)
        return code, out.getvalue(), err.getvalue()


@pytest.fixture
def billing(tmp_path):
    return Billing(tmp_path / "data")
