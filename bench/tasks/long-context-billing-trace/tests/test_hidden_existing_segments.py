"""Copied from tests/test_segments.py in the repository."""

import datetime as dt

from billkit.billing import service_segments
from billkit.models import Subscription


def sub(**data):
    base = {"id": "s", "customer": "c", "plan": "pro", "seats": 2, "start": "2023-01-01"}
    return Subscription.from_dict({**base, **data})


def spans(segments):
    return [(s.plan, s.seats, s.first.isoformat(), s.last.isoformat(), s.days) for s in segments]


def test_hidden_full_month():
    assert spans(service_segments(sub(), 2024, 2)) == [("pro", 2, "2024-02-01", "2024-02-29", 29)]


def test_hidden_plan_change_splits_the_month():
    s = sub(changes=[{"date": "2024-02-15", "plan": "business"}])
    assert spans(service_segments(s, 2024, 2)) == [
        ("pro", 2, "2024-02-01", "2024-02-14", 14),
        ("business", 2, "2024-02-15", "2024-02-29", 15),
    ]
    assert spans(service_segments(s, 2024, 3)) == [("business", 2, "2024-03-01", "2024-03-31", 31)]


def test_hidden_seat_change_and_start_and_end():
    s = sub(start="2024-03-10", end="2024-03-25", changes=[{"date": "2024-03-20", "seats": 5}])
    assert spans(service_segments(s, 2024, 3)) == [
        ("pro", 2, "2024-03-10", "2024-03-19", 10),
        ("pro", 5, "2024-03-20", "2024-03-25", 6),
    ]
    assert service_segments(s, 2024, 4) == []
    assert service_segments(s, 2024, 2) == []


def test_hidden_change_on_the_first_does_not_split():
    s = sub(changes=[{"date": "2024-04-01", "plan": "starter", "seats": 1}])
    assert spans(service_segments(s, 2024, 4)) == [("starter", 1, "2024-04-01", "2024-04-30", 30)]


def test_hidden_no_op_change_is_merged():
    s = sub(changes=[{"date": "2024-05-10", "seats": 2}])
    assert len(service_segments(s, 2024, 5)) == 1
    assert s.state_on(dt.date(2024, 5, 10)) == ("pro", 2)
