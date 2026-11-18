from ..errors import NotFoundError
from ..models import Customer


class CustomerRepository:
    def __init__(self, store):
        self._store = store
        self._cache = None

    def all(self):
        if self._cache is None:
            self._cache = [Customer.from_dict(raw) for raw in self._store.load_list("customers.json", "customers")]
        return list(self._cache)

    def get(self, customer_id):
        for customer in self.all():
            if customer.id == customer_id:
                return customer
        raise NotFoundError(f"no customer {customer_id!r}")
