"""Proration of the monthly subscription fee for partial months."""

from fractions import Fraction

from ..dates import days_in_month
from ..money import round_half_up
from .segments import covers_whole_month


def monthly_fee(plan, seats):
    return plan.price_cents * seats


def segment_charge(plan, segment, year, month):
    """What a segment of service costs, in cents.

    A segment covering the whole month is charged the full monthly fee; a shorter one
    is charged fee x days in the segment / days in the billing month (28-31), rounded to
    the cent.
    """
    fee = monthly_fee(plan, segment.seats)
    if covers_whole_month(segment, year, month):
        return fee
    return round_half_up(Fraction(fee * segment.days, days_in_month(year, month)))
