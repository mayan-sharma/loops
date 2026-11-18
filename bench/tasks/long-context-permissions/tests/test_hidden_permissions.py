import pytest

from deskq.errors import DeskqError, NotFoundError


def permission_denied():
    from deskq.errors import PermissionDenied
    return PermissionDenied


def snapshot(data_dir):
    return {p.name: p.read_bytes() for p in sorted(data_dir.iterdir()) if p.is_file()}


ROLE_USER = {"viewer": "dave", "agent": "bob", "admin": "alice"}

ALLOWED = {
    "view": {"viewer", "agent", "admin"},
    "create": {"viewer", "agent", "admin"},
    "comment": {"agent", "admin"},
    "edit": {"agent", "admin"},
    "assign": {"agent", "admin"},
    "close": {"agent", "admin"},
    "reopen": {"admin"},
    "delete": {"admin"},
    "manage_users": {"admin"},
}

# (label, permission, call) -- every call succeeds when the role is allowed.
OPERATIONS = [
    ("tickets.get", "view", lambda c, a: c.tickets.get(a, 1)),
    ("tickets.list", "view", lambda c, a: c.tickets.list(a)),
    ("comments.list", "view", lambda c, a: c.comments.list(a, 1)),
    ("search", "view", lambda c, a: c.search.search(a, "vpn")),
    ("reports.summary", "view", lambda c, a: c.reports.summary(a)),
    ("assignments.workload", "view", lambda c, a: c.assignments.workload(a)),
    ("users.list", "view", lambda c, a: c.users.list(a)),
    ("exports.export", "view", lambda c, a: c.exports.export(a, "csv")),
    ("tickets.create", "create", lambda c, a: c.tickets.create(a, "Wifi slow in lobby")),
    ("comments.add", "comment", lambda c, a: c.comments.add(a, 2, "Any news?")),
    ("tickets.update", "edit", lambda c, a: c.tickets.update(a, 2, priority="high")),
    ("tickets.start", "edit", lambda c, a: c.tickets.start(a, 2)),
    ("tickets.wait", "edit", lambda c, a: c.tickets.wait(a, 2)),
    ("assignments.assign", "assign", lambda c, a: c.assignments.assign(a, 2, "carol")),
    ("assignments.unassign", "assign", lambda c, a: c.assignments.unassign(a, 1)),
    ("tickets.close", "close", lambda c, a: c.tickets.close(a, 2)),
    ("maintenance.close_stale", "close", lambda c, a: c.maintenance.close_stale(a, 10)),
    ("maintenance.close_stale_dry_run", "close",
     lambda c, a: c.maintenance.close_stale(a, 10, dry_run=True)),
    ("tickets.reopen", "reopen", lambda c, a: c.tickets.reopen(a, 4)),
    ("tickets.delete", "delete", lambda c, a: c.tickets.delete(a, 2)),
    ("users.add", "manage_users", lambda c, a: c.users.add(a, "gina", "Gina Rossi", "agent")),
    ("users.set_role", "manage_users", lambda c, a: c.users.set_role(a, "dave", "agent")),
    ("users.deactivate", "manage_users", lambda c, a: c.users.deactivate(a, "dave")),
]

CASES = [(label, permission, call, role) for label, permission, call in OPERATIONS
         for role in ("viewer", "agent", "admin")]


@pytest.mark.parametrize("label,permission,call,role", CASES,
                         ids=[f"{label}-{role}" for label, _, _, role in CASES])
def test_hidden_service_permission_matrix(ctx, data_dir, label, permission, call, role):
    actor = ctx.user_repo.get(ROLE_USER[role])
    if role in ALLOWED[permission]:
        call(ctx, actor)  # must not raise
        return
    before = snapshot(data_dir)
    with pytest.raises(permission_denied()) as info:
        call(ctx, actor)
    assert info.value.action == permission
    assert info.value.role == role
    assert str(info.value) == f"permission denied: {role} cannot {permission}"
    assert snapshot(data_dir) == before, "a denied operation must not write anything"


def test_hidden_permission_denied_class():
    PermissionDenied = permission_denied()
    exc = PermissionDenied("comment", "viewer")
    assert isinstance(exc, DeskqError)
    assert (exc.action, exc.role) == ("comment", "viewer")
    assert str(exc) == "permission denied: viewer cannot comment"
    assert str(PermissionDenied("manage_users", "agent")) == "permission denied: agent cannot manage_users"


# --- the check comes before lookups and validation

CHECK_FIRST = [
    ("viewer comments on a missing ticket", "dave", "comment",
     lambda c, a: c.comments.add(a, 99, "hello")),
    ("viewer comments on a closed ticket", "dave", "comment",
     lambda c, a: c.comments.add(a, 4, "hello")),
    ("viewer comments with an empty body", "dave", "comment",
     lambda c, a: c.comments.add(a, 2, "   ")),
    ("viewer closes a missing ticket", "dave", "close", lambda c, a: c.tickets.close(a, 99)),
    ("viewer closes a closed ticket", "dave", "close", lambda c, a: c.tickets.close(a, 4)),
    ("viewer edits with nothing to change", "dave", "edit", lambda c, a: c.tickets.update(a, 2)),
    ("viewer edits with a bad priority", "dave", "edit",
     lambda c, a: c.tickets.update(a, 2, priority="huge")),
    ("viewer assigns to a viewer", "dave", "assign",
     lambda c, a: c.assignments.assign(a, 2, "dave")),
    ("viewer unassigns an unassigned ticket", "dave", "assign",
     lambda c, a: c.assignments.unassign(a, 2)),
    ("viewer starts a missing ticket", "dave", "edit", lambda c, a: c.tickets.start(a, 99)),
    ("viewer close_stale with bad days", "dave", "close",
     lambda c, a: c.maintenance.close_stale(a, 0)),
    ("agent reopens an open ticket", "bob", "reopen", lambda c, a: c.tickets.reopen(a, 2)),
    ("agent reopens a missing ticket", "bob", "reopen", lambda c, a: c.tickets.reopen(a, 99)),
    ("agent deletes a missing ticket", "bob", "delete", lambda c, a: c.tickets.delete(a, 99)),
    ("agent sets an unknown role", "bob", "manage_users",
     lambda c, a: c.users.set_role(a, "dave", "boss")),
    ("agent sets the role of a missing user", "bob", "manage_users",
     lambda c, a: c.users.set_role(a, "nobody", "admin")),
    ("agent adds a user with a bad name", "bob", "manage_users",
     lambda c, a: c.users.add(a, "Bad Name", "", "agent")),
    ("agent adds an existing user", "bob", "manage_users",
     lambda c, a: c.users.add(a, "carol", "Carol", "agent")),
    ("agent deactivates a missing user", "bob", "manage_users",
     lambda c, a: c.users.deactivate(a, "nobody")),
    ("agent deactivates themselves", "bob", "manage_users",
     lambda c, a: c.users.deactivate(a, "bob")),
]


@pytest.mark.parametrize("_label,username,permission,call", CHECK_FIRST,
                         ids=[c[0].replace(" ", "-") for c in CHECK_FIRST])
def test_hidden_permission_checked_first(ctx, data_dir, _label, username, permission, call):
    actor = ctx.user_repo.get(username)
    before = snapshot(data_dir)
    with pytest.raises(permission_denied()) as info:
        call(ctx, actor)
    assert info.value.action == permission
    assert snapshot(data_dir) == before


def test_hidden_allowed_errors_unchanged(ctx):
    with pytest.raises(NotFoundError):
        ctx.comments.add(ctx.user_repo.get("bob"), 99, "hello")
    with pytest.raises(NotFoundError):
        ctx.tickets.reopen(ctx.user_repo.get("alice"), 99)


def test_hidden_role_change_takes_effect(ctx):
    alice = ctx.user_repo.get("alice")
    ctx.users.set_role(alice, "dave", "agent")
    dave = ctx.user_repo.get("dave")
    assert ctx.comments.add(dave, 2, "Now I can comment").author == "dave"
    ctx.users.set_role(alice, "bob", "viewer")
    bob = ctx.user_repo.get("bob")
    with pytest.raises(permission_denied()):
        ctx.tickets.close(bob, 2)


def test_hidden_denied_operation_writes_no_audit_entry(ctx):
    dave = ctx.user_repo.get("dave")
    with pytest.raises(permission_denied()):
        ctx.tickets.close(dave, 2)
    with pytest.raises(permission_denied()):
        ctx.tickets.delete(ctx.user_repo.get("bob"), 2)
    assert ctx.audit_log.entries() == []


# --- CLI

CLI_DENIED = [
    ("dave", ["comment", "3", "any news?"], "viewer", "comment"),
    ("dave", ["comment", "99", "any news?"], "viewer", "comment"),
    ("dave", ["edit", "2", "--priority", "high"], "viewer", "edit"),
    ("dave", ["start", "2"], "viewer", "edit"),
    ("dave", ["wait", "2"], "viewer", "edit"),
    ("dave", ["assign", "2", "carol"], "viewer", "assign"),
    ("dave", ["unassign", "1"], "viewer", "assign"),
    ("dave", ["close", "2"], "viewer", "close"),
    ("dave", ["close-stale", "--days", "10", "--dry-run"], "viewer", "close"),
    ("dave", ["reopen", "4"], "viewer", "reopen"),
    ("dave", ["delete", "2"], "viewer", "delete"),
    ("dave", ["user-add", "gina", "--role", "agent"], "viewer", "manage_users"),
    ("bob", ["reopen", "4"], "agent", "reopen"),
    ("bob", ["delete", "2"], "agent", "delete"),
    ("bob", ["delete", "99"], "agent", "delete"),
    ("bob", ["user-add", "gina", "--role", "agent"], "agent", "manage_users"),
    ("bob", ["set-role", "dave", "agent"], "agent", "manage_users"),
    ("bob", ["set-role", "dave", "boss"], "agent", "manage_users"),
    ("bob", ["deactivate", "dave"], "agent", "manage_users"),
]


@pytest.mark.parametrize("username,args,role,permission", CLI_DENIED,
                         ids=[f"{u}-{a[0]}-{a[1]}" for u, a, _, _ in CLI_DENIED])
def test_hidden_cli_denied(cli, data_dir, username, args, role, permission):
    before = snapshot(data_dir)
    code, out, err = cli(username, *args)
    assert (code, out, err) == (3, "", f"error: permission denied: {role} cannot {permission}\n")
    assert snapshot(data_dir) == before


CLI_ALLOWED = [
    ("dave", ["list"]),
    ("dave", ["show", "1"]),
    ("dave", ["comments", "1"]),
    ("dave", ["search", "vpn"]),
    ("dave", ["report"]),
    ("dave", ["workload"]),
    ("dave", ["users"]),
    ("dave", ["export"]),
    ("dave", ["create", "Wifi slow"]),
    ("bob", ["comment", "2", "on it"]),
    ("bob", ["edit", "2", "--priority", "high"]),
    ("bob", ["assign", "2", "carol"]),
    ("bob", ["close", "2"]),
    ("bob", ["close-stale", "--days", "10"]),
    ("alice", ["reopen", "4"]),
    ("alice", ["delete", "2"]),
    ("alice", ["set-role", "dave", "agent"]),
    ("alice", ["user-add", "gina", "--role", "agent"]),
    ("alice", ["deactivate", "dave"]),
]


@pytest.mark.parametrize("username,args", CLI_ALLOWED,
                         ids=[f"{u}-{a[0]}" for u, a in CLI_ALLOWED])
def test_hidden_cli_allowed(cli, username, args):
    code, out, err = cli(username, *args)
    assert (code, err) == (0, "")
    assert out


def test_hidden_cli_other_errors_keep_status_1(cli):
    assert cli("bob", "comment", "99", "hello") == (1, "", "error: no ticket #99\n")
    assert cli("alice", "set-role", "dave", "boss")[0] == 1
    assert cli("zed", "comment", "2", "hello") == (1, "", "error: unknown user 'zed'\n")
