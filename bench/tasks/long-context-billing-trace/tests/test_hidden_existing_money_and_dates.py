"""Copied from tests/test_money_and_dates.py in the repository."""

import datetime as dt
from fractions import Fraction

import pytest

from billkit.dates import days_in_month, inclusive_days, month_bounds, parse_month
from billkit.errors import ValidationError
from billkit.money import format_amount, format_percent, percent_of, round_half_up


@pytest.mark.parametrize("value, expected", [
    (Fraction(5, 2), 3), (Fraction(7, 3), 2), (Fraction(-5, 2), -3), (Fraction(1, 2), 1), (4, 4),
    ("8.125", 8),
])
def test_hidden_round_half_up(value, expected):
    assert round_half_up(value) == expected


def test_hidden_percent_of():
    assert percent_of(39600, 20) == 7920
    assert percent_of(31770, 10) == 3177
    assert percent_of(1250, "8.1") == 101  # 101.25
    assert percent_of(10, 5) == 1  # 0.5 rounds up


def test_hidden_formatting():
    assert format_amount(123456) == "1,234.56"
    assert format_amount(-5) == "-0.05"
    assert format_percent(20) == "20%"
    assert format_percent("8.1") == "8.1%"


def test_hidden_months():
    assert parse_month("2024-02") == (2024, 2)
    assert days_in_month(2024, 2) == 29
    assert days_in_month(2023, 2) == 28
    assert month_bounds(2024, 4) == (dt.date(2024, 4, 1), dt.date(2024, 4, 30))
    assert inclusive_days(dt.date(2024, 2, 15), dt.date(2024, 2, 29)) == 15
    with pytest.raises(ValidationError):
        parse_month("2024-13")
