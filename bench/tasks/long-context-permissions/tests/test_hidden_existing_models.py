import datetime as dt

import pytest

from deskq.errors import StorageError, ValidationError
from deskq.formatters.dates import age
from deskq.formatters.table import Column, render_table
from deskq.models import Priority, Role, Status, Ticket, User, parse_priority, parse_role, parse_status
from deskq.models.ticket import validate_title
from deskq.models.user import validate_username
from deskq.services.sla import sla_status
from deskq.utils.text import normalize_tags, truncate

T = dt.datetime


def test_hidden_parse_enums():
    assert parse_status("In Progress") is Status.IN_PROGRESS
    assert parse_priority(" URGENT ") is Priority.URGENT
    assert parse_role("Admin") is Role.ADMIN
    with pytest.raises(ValidationError, match="unknown role 'boss'"):
        parse_role("boss")


def test_hidden_priority_rank():
    assert [p.rank for p in Priority] == [0, 1, 2, 3]


def test_hidden_validate_title_and_username():
    assert validate_title("  Printer   broken ") == "Printer broken"
    with pytest.raises(ValidationError):
        validate_title("   ")
    assert validate_username("j.doe") == "j.doe"
    with pytest.raises(ValidationError):
        validate_username("J Doe")


def test_hidden_user_round_trip_and_assignability():
    user = User.from_dict({"username": "zoe", "role": "agent"})
    assert user.display_name == "zoe" and user.active
    assert user.can_be_assigned
    assert not User("v", "V", Role.VIEWER).can_be_assigned
    assert not User("x", "X", Role.ADMIN, active=False).can_be_assigned
    assert User.from_dict(user.to_dict()) == user
    with pytest.raises(StorageError):
        User.from_dict({"username": "zoe", "role": "boss"})


def test_hidden_ticket_round_trip():
    ticket = Ticket(id=7, title="t", reporter="dave", created_at=T(2024, 5, 1, 9), updated_at=T(2024, 5, 1, 9),
                    tags=["a"], closed_at=T(2024, 5, 2), status=Status.CLOSED)
    assert Ticket.from_dict(ticket.to_dict()) == ticket
    assert ticket.is_closed and ticket.ref == "#7"


def test_hidden_normalize_tags_and_truncate():
    assert normalize_tags([" Billing Issue ", "billing-issue", "VPN", ""]) == ["billing-issue", "vpn"]
    assert truncate("abcdef", 4) == "abc…"
    assert truncate("abc", 4) == "abc"


def test_hidden_age():
    now = T(2024, 5, 7, 12)
    assert age(T(2024, 5, 7, 11, 15), now) == "45m"
    assert age(T(2024, 5, 7, 7), now) == "5h"
    assert age(T(2024, 5, 4, 12), now) == "3d"
    assert age(T(2024, 3, 1), now) == "9w"


def test_hidden_render_table():
    out = render_table([Column("A", 3, ">"), Column("Name")], [["1", "alpha"], ["22", "b"]])
    assert out == "  A  Name\n----------\n  1  alpha\n 22  b"


def test_hidden_sla():
    ticket = Ticket(id=1, title="t", reporter="d", created_at=T(2024, 5, 1, 9), updated_at=T(2024, 5, 1, 9),
                    priority=Priority.HIGH)
    assert sla_status(ticket, T(2024, 5, 2, 9)).breached is False
    assert sla_status(ticket, T(2024, 5, 3, 9, 1)).breached is True
