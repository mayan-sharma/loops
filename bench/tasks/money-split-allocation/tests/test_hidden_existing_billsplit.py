from decimal import Decimal

import pytest

from billsplit import Bill, allocate, format_cents, split_bill, split_evenly, to_cents


def test_hidden_to_cents():
    assert to_cents("12.50") == 1250
    assert to_cents(12) == 1200
    assert to_cents(Decimal("0.75")) == 75


def test_hidden_to_cents_rejects_floats():
    with pytest.raises(TypeError):
        to_cents(1.5)


def test_hidden_format_cents():
    assert format_cents(1234) == "12.34"
    assert format_cents(5) == "0.05"
    assert format_cents(-5) == "-0.05"
    assert format_cents(0) == "0.00"


def test_hidden_allocate_exact_split():
    assert allocate(90, [1, 1, 1]) == [30, 30, 30]
    assert allocate(1000, [1, 3]) == [250, 750]


def test_hidden_allocate_zero_weight_gets_nothing():
    assert allocate(600, [1, 0, 2]) == [200, 0, 400]


def test_hidden_allocate_validation():
    with pytest.raises(ValueError):
        allocate(-1, [1])
    with pytest.raises(ValueError):
        allocate(100, [])
    with pytest.raises(ValueError):
        allocate(100, [1, -1])
    with pytest.raises(ValueError):
        allocate(100, [0, 0])


def test_hidden_split_evenly():
    assert split_evenly(800, 4) == [200] * 4


def test_hidden_split_bill():
    assert split_bill("90.00", {"ana": 1, "ben": 1, "cleo": 1}) == {
        "ana": "30.00",
        "ben": "30.00",
        "cleo": "30.00",
    }


def test_hidden_bill_with_tip():
    bill = Bill(tip_percent=10)
    bill.add_item("pizza", "24.00", ["ana", "ben"])
    bill.add_item("wine", "30.00", ["ana", "ben", "cleo"])
    assert bill.people() == ["ana", "ben", "cleo"]
    assert bill.subtotal_cents() == 5400
    assert bill.tip_cents() == 540
    assert bill.shares() == {"ana": 2420, "ben": 2420, "cleo": 1100}
    assert bill.total_cents() == 5940


def test_hidden_bill_validation():
    bill = Bill()
    with pytest.raises(ValueError):
        bill.add_item("soup", "4.00", [])
    with pytest.raises(ValueError):
        bill.add_item("soup", "4.00", ["ana", "ana"])


def test_hidden_to_cents_rejects_text():
    with pytest.raises(ValueError):
        to_cents("twelve")


def test_hidden_allocate_total_type():
    with pytest.raises(TypeError):
        allocate("100", [1, 1])
