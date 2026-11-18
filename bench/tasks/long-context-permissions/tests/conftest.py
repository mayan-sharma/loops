import datetime as dt
import json

import pytest

from deskq.cli.context import AppContext
from deskq.cli.main import main
from deskq.utils.clock import FixedClock

NOW = dt.datetime(2024, 5, 7, 12, 0, 0)

USERS = [
    {"username": "alice", "display_name": "Alice Moreau", "role": "admin", "active": True},
    {"username": "bob", "display_name": "Bob Okafor", "role": "agent", "active": True},
    {"username": "carol", "display_name": "Carol Nguyen", "role": "agent", "active": True},
    {"username": "dave", "display_name": "Dave Kim", "role": "viewer", "active": True},
    {"username": "frank", "display_name": "Frank Haddad", "role": "agent", "active": False},
]


def ticket(id, title, status, priority, reporter, assignee, created, updated=None, tags=(),
           closed=None, resolution=None, description=""):
    return {"id": id, "title": title, "description": description, "status": status,
            "priority": priority, "reporter": reporter, "assignee": assignee, "tags": list(tags),
            "created_at": created, "updated_at": updated or created, "closed_at": closed,
            "resolution": resolution}


TICKETS = [
    ticket(1, "VPN drops every 30 minutes", "in_progress", "high", "dave", "bob",
           "2024-05-02T08:14:00Z", "2024-05-06T10:02:00Z", ["vpn", "network"],
           description="Since the client update the VPN disconnects every half hour."),
    ticket(2, "Second monitor for reception", "open", "low", "dave", None, "2024-05-03T09:30:00Z",
           tags=["hardware"]),
    ticket(3, "Payroll export fails with timeout", "waiting", "urgent", "dave", "carol",
           "2024-05-04T07:45:00Z", "2024-05-05T16:20:00Z", ["payroll"]),
    ticket(4, "Printer on floor 2 jams", "closed", "normal", "dave", "bob", "2024-04-22T13:05:00Z",
           "2024-04-25T11:00:00Z", ["hardware", "printer"], closed="2024-04-25T11:00:00Z",
           resolution="replaced the fuser unit"),
    ticket(5, "Password reset email never arrives", "open", "high", "bob", None,
           "2024-05-06T11:12:00Z", tags=["email"]),
    ticket(6, "Calendar invites show wrong time zone", "waiting", "normal", "dave", "bob",
           "2024-04-18T10:10:00Z", "2024-04-20T14:00:00Z", ["calendar"]),
]

COMMENTS = [
    {"id": 1, "ticket_id": 1, "author": "bob", "body": "Can reproduce on the 4.2 client.",
     "created_at": "2024-05-02T09:00:00Z", "internal": False},
    {"id": 2, "ticket_id": 1, "author": "bob", "body": "Vendor ticket VND-88123 opened.",
     "created_at": "2024-05-06T10:02:00Z", "internal": True},
    {"id": 3, "ticket_id": 4, "author": "bob", "body": "Fuser replaced, test page fine.",
     "created_at": "2024-04-25T11:00:00Z", "internal": False},
]


def write_data(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, key, rows in [("users.json", "users", USERS), ("tickets.json", "tickets", TICKETS),
                            ("comments.json", "comments", COMMENTS)]:
        (directory / name).write_text(json.dumps({"version": 1, key: rows}, indent=2),
                                      encoding="utf-8")
    return directory


@pytest.fixture
def data_dir(tmp_path):
    return write_data(tmp_path / "data")


@pytest.fixture
def ctx(data_dir):
    return AppContext(data_dir, FixedClock(NOW))


@pytest.fixture
def user(ctx):
    return ctx.user_repo.get


@pytest.fixture
def cli(data_dir, capsys):
    """Run the CLI as a user; returns (exit status, stdout, stderr)."""

    def run(username, *args):
        env = {"DESKQ_NOW": "2024-05-07T12:00:00Z"}
        code = main(["--data-dir", str(data_dir), "--as", username, *args], environ=env)
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run
