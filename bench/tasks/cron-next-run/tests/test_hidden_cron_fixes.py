import datetime as dt

import pytest

from cronsched import CronSyntaxError, ScheduleError, Scheduler, next_run, next_runs, parse
from cronsched.cli import main

T = dt.datetime


# --- day-of-month OR day-of-week when both are restricted

def test_hidden_first_of_month_or_monday():
    assert next_run("0 9 1 * 1", T(2024, 3, 1, 10, 0)) == T(2024, 3, 4, 9, 0)


def test_hidden_first_of_month_or_monday_sequence():
    assert next_runs("0 9 1 * 1", T(2024, 3, 1, 10, 0), 6) == [
        T(2024, 3, 4, 9), T(2024, 3, 11, 9), T(2024, 3, 18, 9), T(2024, 3, 25, 9),
        T(2024, 4, 1, 9), T(2024, 4, 8, 9)]


def test_hidden_friday_or_thirteenth():
    assert next_runs("0 0 13 * 5", T(2024, 9, 1), 8) == [
        T(2024, 9, 6), T(2024, 9, 13), T(2024, 9, 20), T(2024, 9, 27),
        T(2024, 10, 4), T(2024, 10, 11), T(2024, 10, 13), T(2024, 10, 18)]


def test_hidden_matches_uses_or():
    cron = parse("0 12 15 * 0")
    assert cron.matches(T(2024, 3, 3, 12, 0))    # a Sunday, not the 15th
    assert cron.matches(T(2024, 3, 15, 12, 0))   # the 15th, a Friday
    assert not cron.matches(T(2024, 3, 14, 12, 0))


def test_hidden_or_still_respects_month():
    # June 2024: the 1st is a Saturday, then Mondays from the 3rd.
    assert next_runs("0 0 1 6 1", T(2024, 1, 1), 3) == [
        T(2024, 6, 1), T(2024, 6, 3), T(2024, 6, 10)]


def test_hidden_impossible_day_rescued_by_weekday():
    # Feb 30 never exists, but every Monday in February does.
    assert next_run("0 0 30 2 1", T(2024, 1, 1)) == T(2024, 2, 5)


def test_hidden_only_weekday_restricted_still_ands():
    assert next_run("0 9 * * 1", T(2024, 3, 1, 10, 0)) == T(2024, 3, 4, 9, 0)
    assert not parse("0 9 * * 1").matches(T(2024, 3, 1, 9, 0))


def test_hidden_only_day_of_month_restricted_still_ands():
    assert next_run("0 9 1 * *", T(2024, 3, 1, 10, 0)) == T(2024, 4, 1, 9, 0)


def test_hidden_scheduler_due_uses_or():
    scheduler = Scheduler.from_crontab("0 9 1 * 1 /usr/local/bin/report\n")
    assert [j.name for j in scheduler.due(T(2024, 3, 4, 9, 0))] == ["line1"]
    assert [j.name for j in scheduler.due(T(2024, 5, 1, 9, 0))] == ["line1"]  # a Wednesday
    assert scheduler.due(T(2024, 5, 2, 9, 0)) == []


def test_hidden_cli_first_of_month_or_monday(capsys):
    assert main(["next", "0 9 1 * 1", "--after", "2024-03-01 10:00"]) == 0
    assert capsys.readouterr().out == "2024-03-04 09:00 Mon\n"


# --- 7 means Sunday

def test_hidden_seven_is_sunday():
    assert parse("30 6 * * 7").days_of_week == {0}


def test_hidden_seven_next_run():
    assert next_run("30 6 * * 7", T(2024, 3, 1, 10, 0)) == T(2024, 3, 3, 6, 30)


def test_hidden_cli_seven(capsys):
    assert main(["next", "30 6 * * 7", "--after", "2024-03-01 10:00"]) == 0
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("2024-03-03 06:30 Sun\n", "")


@pytest.mark.parametrize(
    "field,expected",
    [
        ("5-7", {5, 6, 0}),
        ("0,7", {0}),
        ("1-7", {0, 1, 2, 3, 4, 5, 6}),
        ("6,7", {6, 0}),
        ("7,1-2", {0, 1, 2}),
    ],
)
def test_hidden_seven_in_ranges_and_lists(field, expected):
    assert parse(f"0 0 * * {field}").days_of_week == expected


def test_hidden_weekend_with_seven():
    # 2024-03-08 is a Friday.
    assert next_runs("0 18 * * 5-7", T(2024, 3, 8, 19, 0), 3) == [
        T(2024, 3, 9, 18), T(2024, 3, 10, 18), T(2024, 3, 15, 18)]


def test_hidden_seven_matches_sunday():
    cron = parse("0 0 * * 7")
    assert cron.matches(T(2024, 3, 10))
    assert not cron.matches(T(2024, 3, 9))


def test_hidden_sunday_seven_with_day_of_month():
    # The 1st or a Sunday: 2024-03-01 (Fri) is the 1st, then Sunday the 3rd.
    assert next_runs("0 9 1 * 7", T(2024, 2, 29, 12, 0), 2) == [T(2024, 3, 1, 9), T(2024, 3, 3, 9)]


# --- steps on ranges

@pytest.mark.parametrize(
    "expr,attr,expected",
    [
        ("10-30/5 * * * *", "minutes", {10, 15, 20, 25, 30}),
        ("0 0-18/6 * * *", "hours", {0, 6, 12, 18}),
        ("0 0 1-31/10 * *", "days_of_month", {1, 11, 21, 31}),
        ("0 0 * 3-12/3 *", "months", {3, 6, 9, 12}),
        ("0 0 * * 1-5/2", "days_of_week", {1, 3, 5}),
        ("5-5/3 * * * *", "minutes", {5}),
        ("0-10/5,50-59/3 * * * *", "minutes", {0, 5, 10, 50, 53, 56, 59}),
    ],
)
def test_hidden_range_steps_include_the_end(expr, attr, expected):
    assert getattr(parse(expr), attr) == expected


def test_hidden_range_step_next_run():
    assert next_run("10-30/5 * * * *", T(2024, 5, 5, 12, 26)) == T(2024, 5, 5, 12, 30)


def test_hidden_cli_range_step(capsys):
    assert main(["next", "10-30/5 * * * *", "--after", "2024-05-05 12:26", "--count", "3"]) == 0
    assert capsys.readouterr().out == (
        "2024-05-05 12:30 Sun\n2024-05-05 13:10 Sun\n2024-05-05 13:15 Sun\n")


def test_hidden_hour_range_step_sequence():
    assert next_runs("0 0-18/6 * * *", T(2024, 3, 1, 13, 0), 2) == [
        T(2024, 3, 1, 18, 0), T(2024, 3, 2, 0, 0)]


def test_hidden_weekday_range_step_or_first():
    # Tuesdays, Thursdays and Saturdays, or the 1st.
    assert next_runs("0 7 1 * 2-6/2", T(2024, 3, 1, 8, 0), 4) == [
        T(2024, 3, 2, 7), T(2024, 3, 5, 7), T(2024, 3, 7, 7), T(2024, 3, 9, 7)]


# --- things that must keep working

@pytest.mark.parametrize("text", ["0 0 * * 8", "0 0 * * 0-8", "0 0 * * 7-1", "5/10 * * * *",
                                  "0 0 * * MON", "0 0 L * *", "0 0 * * 1#2"])
def test_hidden_still_invalid(text):
    with pytest.raises(CronSyntaxError):
        parse(text)


def test_hidden_impossible_date_still_raises():
    with pytest.raises(ScheduleError):
        next_run("0 0 31 2 *", T(2024, 1, 1))


def test_hidden_star_weekday_is_zero_to_six():
    assert parse("0 0 * * *").days_of_week == frozenset(range(7))
    assert parse("0 0 * * */2").days_of_week == {0, 2, 4, 6}


def test_hidden_weekly_macro_unchanged():
    assert next_run("@weekly", T(2024, 3, 1)) == T(2024, 3, 3)
