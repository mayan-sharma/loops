"""The application context: settings plus the repositories built on the data directory."""

from functools import cached_property

from .config import Settings, load_settings
from .pricing.loyalty import LoyaltyProgram
from .repositories import (ChargeRepository, CouponRepository, CustomerRepository, JsonStore,
                           PaymentRepository, PlanRepository, SubscriptionRepository, TaxRateRepository, UsageRepository)


class AppContext:
    def __init__(self, settings=None):
        self.settings = settings if isinstance(settings, Settings) else load_settings()

    @classmethod
    def for_data_dir(cls, data_dir):
        from pathlib import Path

        return cls(Settings(data_dir=Path(data_dir)))

    @cached_property
    def store(self):
        return JsonStore(self.settings.data_dir)

    @cached_property
    def customers(self):
        return CustomerRepository(self.store)

    @cached_property
    def plans(self):
        return PlanRepository(self.store)

    @cached_property
    def coupons(self):
        return CouponRepository(self.store)

    @cached_property
    def tax_rates(self):
        return TaxRateRepository(self.store)

    @cached_property
    def subscriptions(self):
        return SubscriptionRepository(self.store)

    @cached_property
    def usage(self):
        return UsageRepository(self.store)

    @cached_property
    def charges(self):
        return ChargeRepository(self.store)

    @cached_property
    def payments(self):
        return PaymentRepository(self.store)

    @cached_property
    def loyalty(self):
        return LoyaltyProgram()
