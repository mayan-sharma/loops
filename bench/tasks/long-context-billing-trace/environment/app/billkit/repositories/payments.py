from ..models.payment import Payment


class PaymentRepository:
    def __init__(self, store):
        self._store = store
        self._payments = None

    def all(self):
        if self._payments is None:
            self._payments = [Payment.from_dict(raw) for raw in self._store.load_list("payments.json", "payments")]
        return list(self._payments)

    def for_customer(self, customer_id, until=None):
        """The customer's payments in date order, optionally only those on or before ``until``."""
        payments = [p for p in self.all() if p.customer == customer_id and (until is None or p.date <= until)]
        return sorted(payments, key=lambda p: p.date)
