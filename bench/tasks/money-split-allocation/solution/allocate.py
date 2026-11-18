"""Splitting a number of cents between several shares."""

from collections.abc import Sequence
from fractions import Fraction


def _check(total_cents: int, weights: Sequence) -> None:
    if isinstance(total_cents, bool) or not isinstance(total_cents, int):
        raise TypeError("total_cents must be an int")
    if total_cents < 0:
        raise ValueError("total_cents must not be negative")
    if len(weights) == 0:
        raise ValueError("need at least one weight")
    if any(w < 0 for w in weights):
        raise ValueError("weights must not be negative")
    if sum(weights) == 0:
        raise ValueError("weights must not all be zero")


def allocate(total_cents: int, weights: Sequence) -> list[int]:
    """Splits total_cents in proportion to weights; one share per weight, same order.

    Each share gets the floor of its exact portion; the cents left over go one each to the
    shares with the largest fractional remainders, earlier shares first on ties.
    """
    _check(total_cents, weights)
    exact_weights = [Fraction(w) for w in weights]
    total_weight = sum(exact_weights)
    exact = [total_cents * w / total_weight for w in exact_weights]
    shares = [int(x.numerator // x.denominator) for x in exact]
    leftover = total_cents - sum(shares)
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i] - shares[i]), i))
    for i in order[:leftover]:
        shares[i] += 1
    return shares


def split_evenly(total_cents: int, n: int) -> list[int]:
    """Splits total_cents into n shares that are as equal as possible."""
    if n < 1:
        raise ValueError("need at least one share")
    return allocate(total_cents, [1] * n)
