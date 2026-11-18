import pytest

from ledgerlite import Money
from ledgerlite.money import total


@pytest.mark.parametrize(
    "text,cents",
    [
        ("12", 1200),
        ("12.5", 1250),
        ("-0.07", -7),
        ("1,234.50", 123450),
        ("(12.00)", -1200),
        (" +3.10 ", 310),
    ],
)
def test_parse(text, cents):
    assert Money.parse(text) == Money(cents, "USD")


@pytest.mark.parametrize("text", ["", "12.345", "1,23.00", "abc", "--1"])
def test_parse_rejects(text):
    with pytest.raises(ValueError):
        Money.parse(text)


def test_arithmetic():
    a, b = Money(1000), Money(250)
    assert a + b == Money(1250)
    assert a - b == Money(750)
    assert -a == Money(-1000)
    assert b * 3 == Money(750)


def test_currency_mismatch():
    with pytest.raises(ValueError):
        Money(100, "USD") + Money(100, "EUR")


def test_str_and_total():
    assert str(Money(-705, "EUR")) == "-7.05 EUR"
    assert total([Money(1), Money(2), Money(3)]) == Money(6)
