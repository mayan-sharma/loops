import datetime as dt

import pytest

from cronsched import CronSyntaxError, Job, Scheduler
from cronsched.cli import main

T = dt.datetime

CRONTAB = """\
# nightly maintenance
0 2 * * *     /usr/local/bin/backup --full
*/30 * * * *  /usr/local/bin/sync-mirrors
@hourly       /usr/local/bin/rotate-logs

15 9 * * 1-5  /usr/local/bin/standup-reminder
"""


def test_hidden_from_crontab():
    scheduler = Scheduler.from_crontab(CRONTAB)
    assert sorted(scheduler.jobs) == ["line2", "line3", "line4", "line6"]
    assert scheduler.jobs["line2"].command == "/usr/local/bin/backup --full"
    assert scheduler.jobs["line4"].schedule.minutes == {0}


def test_hidden_due():
    scheduler = Scheduler.from_crontab(CRONTAB)
    assert [j.name for j in scheduler.due(T(2024, 3, 4, 2, 0))] == ["line2", "line3", "line4"]
    assert [j.name for j in scheduler.due(T(2024, 3, 4, 9, 15))] == ["line6"]
    assert scheduler.due(T(2024, 3, 4, 9, 16)) == []


def test_hidden_disabled_jobs_are_never_due():
    scheduler = Scheduler()
    scheduler.add(Job.create("a", "* * * * *", "true", enabled=False))
    assert scheduler.due(T(2024, 3, 4, 2, 0)) == []
    assert scheduler.upcoming(T(2024, 3, 4, 2, 0)) == []


def test_hidden_upcoming():
    scheduler = Scheduler.from_crontab(CRONTAB)
    upcoming = scheduler.upcoming(T(2024, 3, 4, 8, 50), limit=3)
    assert [(when, job.name) for when, job in upcoming] == [
        (T(2024, 3, 4, 9, 0), "line3"),
        (T(2024, 3, 4, 9, 0), "line4"),
        (T(2024, 3, 4, 9, 15), "line6"),
    ]


def test_hidden_duplicate_names_rejected():
    scheduler = Scheduler()
    scheduler.add(Job.create("a", "* * * * *", "true"))
    with pytest.raises(ValueError):
        scheduler.add(Job.create("a", "0 * * * *", "false"))


def test_hidden_crontab_errors_carry_line_numbers():
    with pytest.raises(CronSyntaxError, match="line 2"):
        Scheduler.from_crontab("# ok\n61 * * * * cmd\n")
    with pytest.raises(CronSyntaxError, match="line 1: missing command"):
        Scheduler.from_crontab("0 0 * * *\n")


def test_hidden_cli_next(capsys):
    assert main(["next", "0 9 * * 1-5", "--after", "2024-03-08 09:00", "--count", "2"]) == 0
    assert capsys.readouterr().out == "2024-03-11 09:00 Mon\n2024-03-12 09:00 Tue\n"


def test_hidden_cli_due(tmp_path, capsys):
    crontab = tmp_path / "crontab"
    crontab.write_text(CRONTAB, encoding="utf-8")
    assert main(["due", str(crontab), "--at", "2024-03-04 09:15"]) == 0
    assert capsys.readouterr().out == "line6\t/usr/local/bin/standup-reminder\n"


def test_hidden_cli_bad_expression(capsys):
    assert main(["next", "99 * * * *", "--after", "2024-03-08 09:00"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: ")
