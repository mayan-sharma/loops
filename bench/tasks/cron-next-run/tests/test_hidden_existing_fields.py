import pytest

from cronsched.errors import CronSyntaxError
from cronsched.fields import DAY_OF_MONTH, DAY_OF_WEEK, HOUR, MINUTE, MONTH, parse_field


def test_hidden_star_covers_the_whole_range():
    assert parse_field("*", MINUTE) == frozenset(range(60))
    assert parse_field("*", DAY_OF_MONTH) == frozenset(range(1, 32))
    assert parse_field("*", MONTH) == frozenset(range(1, 13))


def test_hidden_star_with_step():
    assert parse_field("*/15", MINUTE) == {0, 15, 30, 45}
    assert parse_field("*/10", DAY_OF_MONTH) == {1, 11, 21, 31}
    assert parse_field("*/5", HOUR) == {0, 5, 10, 15, 20}


def test_hidden_single_values_and_lists():
    assert parse_field("7", HOUR) == {7}
    assert parse_field("1,15,30", MINUTE) == {1, 15, 30}
    assert parse_field("05", MINUTE) == {5}


def test_hidden_plain_range_is_inclusive():
    assert parse_field("9-17", HOUR) == frozenset(range(9, 18))
    assert parse_field("1-5", DAY_OF_WEEK) == {1, 2, 3, 4, 5}


def test_hidden_list_of_ranges_and_values():
    assert parse_field("1-3,10,20-21", DAY_OF_MONTH) == {1, 2, 3, 10, 20, 21}


@pytest.mark.parametrize(
    "text,spec",
    [
        ("60", MINUTE),
        ("24", HOUR),
        ("0", DAY_OF_MONTH),
        ("13", MONTH),
        ("abc", MINUTE),
        ("-5", MINUTE),
        ("", MINUTE),
        ("1,,2", MINUTE),
        ("5-1", HOUR),
        ("*/0", MINUTE),
        ("*/x", MINUTE),
        ("5/10", MINUTE),
        ("1-", HOUR),
    ],
)
def test_hidden_invalid_fields(text, spec):
    with pytest.raises(CronSyntaxError):
        parse_field(text, spec)


def test_hidden_out_of_range_message_names_the_field():
    with pytest.raises(CronSyntaxError, match="hour value 24 out of range 0-23"):
        parse_field("24", HOUR)
