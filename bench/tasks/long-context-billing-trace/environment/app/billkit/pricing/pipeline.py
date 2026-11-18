"""The pricing pipeline: discounts are applied by a fixed sequence of steps."""

from dataclasses import dataclass

from .steps import CouponStep, LoyaltyStep


@dataclass(frozen=True)
class PricingInput:
    customer: object
    coupon: object  # Coupon or None
    loyalty: object  # LoyaltyProgram


class PricingPipeline:
    def __init__(self, steps=None):
        self.steps = list(steps) if steps is not None else default_steps()

    def run(self, invoice, pricing):
        for step in self.steps:
            step.apply(invoice, pricing)
        return invoice


def default_steps():
    return [CouponStep(), LoyaltyStep()]
