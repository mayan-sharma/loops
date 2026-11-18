import pytest

from deskq.errors import NotFoundError, TransitionError, ValidationError
from deskq.models import Priority, Role, Status
from deskq.services import TicketFilter


def test_hidden_list_active_sorted_by_priority_then_age(ctx, user):
    tickets = ctx.tickets.list(user("dave"))
    assert [t.id for t in tickets] == [3, 1, 5, 6, 2]


def test_hidden_list_filters(ctx, user):
    alice = user("alice")
    assert [t.id for t in ctx.tickets.list(alice, TicketFilter(include_closed=True))] == [3, 1, 5, 6, 4, 2]
    assert [t.id for t in ctx.tickets.list(alice, TicketFilter(assignee="bob"))] == [1, 6]
    assert [t.id for t in ctx.tickets.list(alice, TicketFilter(assignee="-"))] == [5, 2]
    assert [t.id for t in ctx.tickets.list(alice, TicketFilter(status=Status.CLOSED))] == [4]
    assert [t.id for t in ctx.tickets.list(alice, TicketFilter(tag="hardware"))] == [2]


def test_hidden_create_ticket(ctx, user):
    ticket = ctx.tickets.create(user("dave"), "  Wifi slow  in lobby", "Very slow", "high", ["Network"])
    assert ticket.id == 7
    assert ticket.title == "Wifi slow in lobby"
    assert ticket.reporter == "dave"
    assert ticket.priority is Priority.HIGH
    assert ticket.tags == ["network"]
    assert ctx.tickets.get(user("bob"), 7).title == "Wifi slow in lobby"
    assert ctx.audit_log.entries(7) == [{"at": "2024-05-07T12:00:00Z", "actor": "dave",
                                         "action": "create", "ticket": 7}]


def test_hidden_update_ticket(ctx, user):
    ticket = ctx.tickets.update(user("bob"), 2, priority="high", add_tags=["Desk"], remove_tags=["hardware"])
    assert ticket.priority is Priority.HIGH
    assert ticket.tags == ["desk"]
    with pytest.raises(ValidationError, match="nothing to change"):
        ctx.tickets.update(user("bob"), 2)


def test_hidden_workflow(ctx, user):
    bob = user("bob")
    assert ctx.tickets.start(bob, 2).status is Status.IN_PROGRESS
    assert ctx.tickets.wait(bob, 2).status is Status.WAITING
    closed = ctx.tickets.close(bob, 2, "  delivered ")
    assert closed.status is Status.CLOSED and closed.resolution == "delivered"
    with pytest.raises(TransitionError, match="already closed"):
        ctx.tickets.close(bob, 2)
    with pytest.raises(TransitionError):
        ctx.tickets.start(bob, 2)


def test_hidden_reopen_by_admin(ctx, user):
    ticket = ctx.tickets.reopen(user("alice"), 4)
    assert ticket.status is Status.OPEN
    assert ticket.closed_at is None and ticket.resolution is None


def test_hidden_delete_by_admin_removes_comments(ctx, user):
    ctx.tickets.delete(user("alice"), 1)
    with pytest.raises(NotFoundError):
        ctx.tickets.get(user("alice"), 1)
    assert ctx.comment_repo.for_ticket(1) == []
    assert ctx.audit_log.entries(1)[-1]["action"] == "delete"


def test_hidden_comments(ctx, user):
    comment = ctx.comments.add(user("carol"), 3, "Asked payroll for the parameters.")
    assert comment.id == 4 and comment.author == "carol" and not comment.internal
    assert [c.id for c in ctx.comments.list(user("dave"), 3)] == [4]
    with pytest.raises(ValidationError, match="closed"):
        ctx.comments.add(user("carol"), 4, "late")
    with pytest.raises(ValidationError):
        ctx.comments.add(user("carol"), 3, "   ")


def test_hidden_assignment(ctx, user):
    ticket = ctx.assignments.assign(user("bob"), 5, "carol")
    assert ticket.assignee == "carol"
    with pytest.raises(ValidationError, match="viewer"):
        ctx.assignments.assign(user("bob"), 5, "dave")
    with pytest.raises(ValidationError, match="deactivated"):
        ctx.assignments.assign(user("bob"), 5, "frank")
    assert ctx.assignments.unassign(user("bob"), 5).assignee is None
    assert ctx.assignments.workload(user("dave")) == [("-", 2), ("bob", 2), ("carol", 1), ("alice", 0)]


def test_hidden_users(ctx, user):
    alice = user("alice")
    added = ctx.users.add(alice, "gina", "Gina  Rossi", "agent")
    assert added.role is Role.AGENT and added.display_name == "Gina Rossi"
    assert ctx.users.set_role(alice, "gina", "admin").role is Role.ADMIN
    assert ctx.users.deactivate(alice, "gina").active is False
    with pytest.raises(ValidationError, match="still owns #1, #6"):
        ctx.users.deactivate(alice, "bob")
    assert [u.username for u in ctx.users.list(user("dave"))] == ["alice", "bob", "carol", "dave"]


def test_hidden_search(ctx, user):
    hits = ctx.search.search(user("dave"), "vpn client")
    assert [(h.ticket.id, h.score) for h in hits] == [(1, 8)]
    assert ctx.search.search(user("dave"), "fuser")[0].ticket.id == 4
    assert ctx.search.search(user("dave"), "fuser", include_closed=False) == []


def test_hidden_report(ctx, user):
    summary = ctx.reports.summary(user("dave"))
    assert summary.active == 5
    assert summary.unassigned == 2
    assert summary.oldest_active.id == 6


def test_hidden_close_stale(ctx, user):
    closed = ctx.maintenance.close_stale(user("alice"), days=10)
    assert [t.id for t in closed] == [6]
    assert ctx.tickets.get(user("alice"), 6).status is Status.CLOSED


def test_hidden_export(ctx, user):
    lines = ctx.exports.export(user("dave"), "csv").splitlines()
    assert lines[0].startswith("id,title,status")
    assert len(lines) == 7
