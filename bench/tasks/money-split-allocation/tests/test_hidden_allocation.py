import random
from decimal import Decimal
from fractions import Fraction

import pytest

from billsplit import Bill, allocate, split_bill, split_evenly, to_cents


@pytest.mark.parametrize(
    "amount, cents",
    [
        ("19.99", 1999),
        ("0.29", 29),
        ("1.15", 115),
        ("4.35", 435),
        ("-4.35", -435),
        ("12.5", 1250),
        ("1.500", 150),
        (12, 1200),
        (Decimal("0.07"), 7),
        ("1234567890123.45", 123456789012345),
    ],
)
def test_hidden_to_cents_exact(amount, cents):
    assert to_cents(amount) == cents


@pytest.mark.parametrize("amount", ["12.345", "0.001", Decimal("9.999")])
def test_hidden_to_cents_rejects_fractions_of_a_cent(amount):
    with pytest.raises(ValueError):
        to_cents(amount)


@pytest.mark.parametrize(
    "total, weights, expected",
    [
        (1000, [1, 1, 1], [334, 333, 333]),
        (200, [1, 1, 1], [67, 67, 66]),
        (2, [1, 1, 1], [1, 1, 0]),
        (10, [1, 3], [3, 7]),
        (101, [3, 1], [76, 25]),
        (7, [Decimal("0.5"), Decimal("0.25"), Decimal("0.25")], [3, 2, 2]),
        (5, [0, 1, 1], [0, 3, 2]),
        (1, [1, 1, 1, 1, 1], [1, 0, 0, 0, 0]),
        (5, [1] * 7, [1, 1, 1, 1, 1, 0, 0]),
        (100, [1, 2, 3, 4, 5, 6], [5, 9, 14, 19, 24, 29]),
        (0, [1, 2], [0, 0]),
        (999, [5], [999]),
    ],
)
def test_hidden_allocate_examples(total, weights, expected):
    assert allocate(total, weights) == expected


def test_hidden_ties_go_to_earlier_shares():
    assert allocate(3, [1, 1, 1, 1, 1]) == [1, 1, 1, 0, 0]
    assert allocate(3, [2, 1, 1, 1, 1, 2]) == [1, 1, 0, 0, 0, 1]


def test_hidden_largest_remainder_beats_position():
    # exact portions 1.2, 1.4, 1.4: the first share has the smallest remainder
    assert allocate(4, [6, 7, 7]) == [1, 2, 1]
    # exact portions 1.25, 0.75, 2.0: the 0.75 remainder wins
    assert allocate(4, [5, 3, 8]) == [1, 1, 2]


def test_hidden_huge_totals_stay_exact():
    total = 10**18 + 1
    assert allocate(total, [1, 1]) == [5 * 10**17 + 1, 5 * 10**17]
    assert sum(allocate(total, [1, 2, 4])) == total


def test_hidden_decimal_weights():
    assert allocate(1000, [Decimal("0.1"), Decimal("0.2"), Decimal("0.3")]) == [167, 333, 500]


def test_hidden_seeded_properties():
    rng = random.Random(20261113)
    for _ in range(300):
        total = rng.randrange(0, 100000)
        weights = [rng.randrange(0, 20) for _ in range(rng.randrange(1, 8))]
        if sum(weights) == 0:
            weights[0] = 1
        shares = allocate(total, weights)
        assert len(shares) == len(weights)
        assert all(isinstance(s, int) for s in shares)
        assert sum(shares) == total
        exact = [Fraction(total * w, sum(weights)) for w in weights]
        bumped = []
        for i, (share, portion) in enumerate(zip(shares, exact)):
            floor = portion.numerator // portion.denominator
            assert share in (floor, floor + 1)
            if share == floor + 1:
                bumped.append(i)
        # every bumped share has a remainder at least as large as every share that wasn't,
        # and a strictly larger one than any later share that wasn't
        rem = [p - (p.numerator // p.denominator) for p in exact]
        for i in bumped:
            for j in range(len(weights)):
                if j in bumped:
                    continue
                assert rem[i] >= rem[j]
                if rem[i] == rem[j]:
                    assert i < j


def test_hidden_split_evenly():
    assert split_evenly(1000, 3) == [334, 333, 333]
    assert split_evenly(10, 4) == [3, 3, 2, 2]


def test_hidden_split_bill_adds_up():
    assert split_bill("10.00", {"ana": 1, "ben": 1, "cleo": 1}) == {
        "ana": "3.34",
        "ben": "3.33",
        "cleo": "3.33",
    }
    assert split_bill("19.99", {"ana": 1}) == {"ana": "19.99"}
    assert split_bill("0.29", {"ana": 1, "ben": 1}) == {"ana": "0.15", "ben": "0.14"}


def test_hidden_bill_shares_add_up():
    bill = Bill(tip_percent=15)
    bill.add_item("nachos", "10.00", ["ana", "ben", "cleo"])
    bill.add_item("beer", "7.00", ["ben"])
    assert bill.item_shares() == {"ana": 334, "ben": 1033, "cleo": 333}
    assert bill.tip_cents() == 255
    assert bill.shares() == {"ana": 384, "ben": 1188, "cleo": 383}
    assert sum(bill.shares().values()) == bill.total_cents() == 1955


def test_hidden_bill_with_awkward_prices():
    bill = Bill(tip_percent=Decimal("12.5"))
    bill.add_item("tea", "1.15", ["ana", "ben"])
    bill.add_item("cake", "4.35", ["cleo", "ana", "ben"])
    bill.add_item("soup", "0.29", ["ben", "cleo"])
    assert bill.subtotal_cents() == 579
    assert sum(bill.item_shares().values()) == 579
    assert sum(bill.shares().values()) == bill.total_cents()
