"""Per-customer activity: subscriptions, metered usage and one-off charges."""

from ..models import OneOffCharge, Subscription, UsageRecord


class SubscriptionRepository:
    def __init__(self, store):
        self._store = store
        self._subs = None

    def all(self):
        if self._subs is None:
            self._subs = [Subscription.from_dict(raw)
                          for raw in self._store.load_list("subscriptions.json", "subscriptions")]
        return list(self._subs)

    def for_customer(self, customer_id):
        return [s for s in self.all() if s.customer == customer_id]


class UsageRepository:
    def __init__(self, store):
        self._store = store
        self._records = None

    def all(self):
        if self._records is None:
            self._records = [UsageRecord.from_dict(raw) for raw in self._store.load_list("usage.json", "usage")]
        return list(self._records)

    def calls_between(self, customer_id, first, last):
        return sum(r.calls for r in self.all() if r.customer == customer_id and first <= r.date <= last)


class ChargeRepository:
    def __init__(self, store):
        self._store = store
        self._charges = None

    def all(self):
        if self._charges is None:
            self._charges = [OneOffCharge.from_dict(raw) for raw in self._store.load_list("charges.json", "charges")]
        return list(self._charges)

    def between(self, customer_id, first, last):
        return [c for c in self.all() if c.customer == customer_id and first <= c.date <= last]
