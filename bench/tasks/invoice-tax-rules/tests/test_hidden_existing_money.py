import pytest

from invoicer import format_cents, parse_amount


@pytest.mark.parametrize("text, cents", [
    ("12.50", 1250), ("12.5", 1250), ("3", 300), ("0.05", 5), ("-3", -300), (" 7.25 ", 725),
])
def test_hidden_parse_amount(text, cents):
    assert parse_amount(text) == cents


@pytest.mark.parametrize("text", ["", "1.234", "1,000.00", "abc", "+5"])
def test_hidden_parse_amount_rejects(text):
    with pytest.raises(ValueError):
        parse_amount(text)


@pytest.mark.parametrize("cents, text", [
    (0, "0.00"), (5, "0.05"), (1250, "12.50"), (123456789, "1,234,567.89"), (-5, "-0.05"),
    (-120000, "-1,200.00"),
])
def test_hidden_format_cents(cents, text):
    assert format_cents(cents) == text
