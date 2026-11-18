"""The loyalty programme: customers with a tier get a percentage off their recurring charges."""

from ..money import format_percent

#: Discount percentage per tier. Customers with tier "none" get nothing.
TIER_RATES = {"silver": 5, "gold": 10, "platinum": 15}


class LoyaltyProgram:
    def __init__(self, rates=None):
        self.rates = dict(TIER_RATES if rates is None else rates)

    def rate_for(self, tier):
        """Percentage for ``tier`` (0 when the tier earns nothing)."""
        return self.rates.get(tier, 0)

    def describe(self, tier):
        return f"loyalty {tier} ({format_percent(self.rate_for(tier))})"
