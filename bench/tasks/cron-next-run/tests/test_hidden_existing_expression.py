import datetime as dt

import pytest

from cronsched import CronExpression, CronSyntaxError, cron_weekday, parse


def test_hidden_parse_fields():
    cron = parse("30 6 1,15 * 1-5")
    assert cron.minutes == {30}
    assert cron.hours == {6}
    assert cron.days_of_month == {1, 15}
    assert cron.months == frozenset(range(1, 13))
    assert cron.days_of_week == {1, 2, 3, 4, 5}
    assert cron.dom_restricted and cron.dow_restricted


def test_hidden_restriction_flags():
    cron = parse("0 0 * * *")
    assert not cron.dom_restricted
    assert not cron.dow_restricted
    assert parse("0 0 1 * *").dom_restricted
    assert not parse("0 0 1 * *").dow_restricted


def test_hidden_extra_whitespace_is_fine():
    assert parse("  0   12  *\t* *  ").hours == {12}


@pytest.mark.parametrize(
    "macro,equivalent",
    [
        ("@hourly", "0 * * * *"),
        ("@daily", "0 0 * * *"),
        ("@midnight", "0 0 * * *"),
        ("@weekly", "0 0 * * 0"),
        ("@monthly", "0 0 1 * *"),
        ("@yearly", "0 0 1 1 *"),
        ("@annually", "0 0 1 1 *"),
    ],
)
def test_hidden_macros(macro, equivalent):
    a, b = parse(macro), parse(equivalent)
    assert (a.minutes, a.hours, a.days_of_month, a.months, a.days_of_week) == (
        b.minutes, b.hours, b.days_of_month, b.months, b.days_of_week)


@pytest.mark.parametrize("text", ["", "* * * *", "* * * * * *", "@sometimes", "61 * * * *"])
def test_hidden_invalid_expressions(text):
    with pytest.raises(CronSyntaxError):
        parse(text)


def test_hidden_syntax_error_is_a_value_error():
    with pytest.raises(ValueError):
        CronExpression.parse("nope")


def test_hidden_cron_weekday_numbering():
    assert cron_weekday(dt.date(2024, 3, 3)) == 0  # Sunday
    assert cron_weekday(dt.date(2024, 3, 4)) == 1  # Monday
    assert cron_weekday(dt.date(2024, 3, 9)) == 6  # Saturday


def test_hidden_matches():
    cron = parse("15 9 * * 1-5")
    assert cron.matches(dt.datetime(2024, 3, 4, 9, 15))
    assert cron.matches(dt.datetime(2024, 3, 4, 9, 15, 42))
    assert not cron.matches(dt.datetime(2024, 3, 3, 9, 15))  # Sunday
    assert not cron.matches(dt.datetime(2024, 3, 4, 9, 16))


def test_hidden_matches_day_of_month_only():
    cron = parse("0 0 13 * *")
    assert cron.matches(dt.datetime(2024, 9, 13))
    assert not cron.matches(dt.datetime(2024, 9, 14))
