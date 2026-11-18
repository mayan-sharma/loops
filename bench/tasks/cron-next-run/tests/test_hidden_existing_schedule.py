import datetime as dt

import pytest

from cronsched import ScheduleError, next_run, next_runs, parse

T = dt.datetime


def test_hidden_every_minute():
    assert next_run("* * * * *", T(2024, 3, 1, 10, 0)) == T(2024, 3, 1, 10, 1)


def test_hidden_strictly_after():
    assert next_run("30 10 * * *", T(2024, 3, 1, 10, 30)) == T(2024, 3, 2, 10, 30)


def test_hidden_seconds_are_dropped():
    assert next_run("30 10 * * *", T(2024, 3, 1, 10, 29, 59, 999)) == T(2024, 3, 1, 10, 30)


def test_hidden_rolls_over_hour_day_month_year():
    assert next_run("0 * * * *", T(2024, 3, 1, 10, 0)) == T(2024, 3, 1, 11, 0)
    assert next_run("5 0 * * *", T(2024, 3, 31, 23, 59)) == T(2024, 4, 1, 0, 5)
    assert next_run("0 0 1 1 *", T(2024, 6, 1)) == T(2025, 1, 1)


def test_hidden_every_fifteen_minutes():
    assert next_runs("*/15 * * * *", T(2024, 3, 1, 10, 7), 3) == [
        T(2024, 3, 1, 10, 15), T(2024, 3, 1, 10, 30), T(2024, 3, 1, 10, 45)]


def test_hidden_weekdays_at_nine():
    # 2024-03-08 is a Friday.
    assert next_runs("0 9 * * 1-5", T(2024, 3, 8, 9, 0), 2) == [
        T(2024, 3, 11, 9, 0), T(2024, 3, 12, 9, 0)]


def test_hidden_day_of_month_skips_short_months():
    assert next_run("0 12 31 * *", T(2024, 4, 1)) == T(2024, 5, 31, 12, 0)


def test_hidden_leap_day():
    assert next_run("0 0 29 2 *", T(2024, 3, 1)) == T(2028, 2, 29)


def test_hidden_impossible_date_raises():
    with pytest.raises(ScheduleError):
        next_run("0 0 31 2 *", T(2024, 1, 1))


def test_hidden_accepts_parsed_expression():
    cron = parse("45 23 * * *")
    assert next_run(cron, T(2024, 3, 1)) == T(2024, 3, 1, 23, 45)


def test_hidden_timezone_is_kept():
    tz = dt.timezone(dt.timedelta(hours=2))
    assert next_run("0 8 * * *", T(2024, 3, 1, 9, 0, tzinfo=tz)) == T(2024, 3, 2, 8, 0, tzinfo=tz)


def test_hidden_negative_count_rejected():
    with pytest.raises(ValueError):
        next_runs("* * * * *", T(2024, 1, 1), -1)
